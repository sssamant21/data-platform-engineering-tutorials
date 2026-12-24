# Chapter 42 — Redis Enterprise Upgrades, Maintenance & Change Engineering

[← Previous · 41](41-redis-enterprise-capacity-planning-scaling-resource-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 43 →](43-redis-enterprise-automation-api-cli-iac-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 6 — Observability, Reliability, Change & Governance\
**Level:** Advanced → Production Change Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators\
**Lab type:** Upgrade-path validation, compatibility review, recovery readiness, N-1 prechecks, rolling maintenance, reconnect testing, rollback planning, failure injection, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Plan a Redis Software change from the first compatibility check through the return to normal service. The objective is to preserve correct application behavior, recoverable data and sufficient capacity while components change versions.

After this chapter, you should be able to distinguish cluster software from database compatibility versions, choose an upgrade method, identify unsafe transitions, rehearse recovery and decide whether to proceed after each step. The worked examples use self-managed Redis Software. Operator-managed deployments follow section 17.

# 2. Core Production Principle

Treat each version transition as a separate decision. A supported cluster upgrade can still leave a database, module or client incompatible. A successful installer exit confirms only one part of the change.

Before the window, name the person authorized to stop the rollout, identify the last reversible action and reserve enough time for recovery. If compatibility, service health or the recovery path is uncertain, hold the next step.

# Part 1 --- Change Inventory

## 3. Record

Capture a dated, sanitized inventory from the management plane. Record exact builds, including patch levels, for each planned transition.

| Scope | Record before the change |
| --- | --- |
| Cluster | Cluster ID, each node's build, management primary, node roles, OS, architecture, license, node health and failure domains |
| Database | Database ID, Redis compatibility version, shard placement, replica state, persistence, memory limit, endpoints and traffic owner |
| Dependencies | Module versions and arguments, client library and protocol, TLS trust, ACL role, scripts, automation and monitoring jobs |
| Cross-cluster | Replica Of source and destination, Active-Active participants, synchronization status and protocol requirements |
| Recovery | Backup run, capture time, artifact inventory, restore target and last validated restore |
| Kubernetes | Distribution, operator, CRDs, REC and database resources, image versions, upgrade automation and storage |

For a self-managed cluster, use an authorized administrative session. These are inspection commands. Run rlcheck locally on each node. Store redacted summaries in the change record.

```text
rladmin status nodes
rladmin status extra all
rlcheck
```

Identify the cluster management primary separately from database primary shards. A node can host a primary shard without leading the cluster. In Cluster Manager, compare the cluster configuration with the About view of each database. The nodes API exposes `supported_database_versions`.

# Part 2 --- Supported Upgrade Path

## 4. Validate

1. Find the exact source row and target column in the [Redis Software upgrade matrix](https://redis.io/docs/latest/operate/rs/references/upgrade-paths/). Save its date and all applicable footnotes.
2. If a direct move is unsupported, select an intermediate release supported on both sides. Validate every hop independently, including lifecycle, OS support, package availability and required ports.
3. For each hop, compare every database version with the versions supported by the destination cluster. If a database needs an intermediate version, upgrade it separately while the current cluster is fully healthy and supports both database versions.
4. Recheck the inventory after each hop. Do not perform database changes during a mixed-version cluster transition.

**Worked matrix example.** The referenced matrix excludes a direct cluster move from 6.4.x to 8.2.x. It lists 6.4.x to 7.22.x and 7.22.x to 8.2.x as candidate transitions. The first requires the internal ports reserved in 7.22. The older rlcheck does not cover those ports. Verify the required inter-node rules with the network owner. This historical example demonstrates how to read the table. It does not establish current support for an installed build.

# Part 3 --- Compatibility Review

## 5. Test

| Dependency | Rehearsal and expected evidence |
| --- | --- |
| Database version | Confirm the cluster is fully upgraded and operational for the proposed database transition. Verify both source and target database versions are supported. Record the chosen target explicitly. |
| Client | Replay representative reads, writes, pipelines and error handling. Check RESP reply shapes and deserialization with the exact library version. |
| Modules | Verify the compatible module is available on the cluster before changing its database binding. Test module arguments, indexes, queries and restored data in isolation. |
| Access | Establish fresh TLS connections with hostname verification. Confirm the named user's intended operations and permission denials. |
| Tooling | Compare management API fields, automation results, metric names, units and alert delivery with the baseline. |

One release-specific example is the Redis 7.2 database upgrade guidance for applications issuing Redis Stack commands through Go-Redis 9+ or Lettuce 6+. Redis recommends configuring RESP2 before that transition because reply changes under RESP3 can affect applications. Check the actual client and target release before applying this advice.

**Replica Of.** Upgrade the destination database before its source. Verify synchronization after each step.

**Active-Active.** For the database upgrade, first complete the required software upgrades across all participating clusters and confirm every participant supports the target. Redis documents coordinated database upgrades for participants all running Redis Software 8.0.18 or later. Otherwise verify the supported manual procedure. Finish all participants before changing global membership. Check CRDB protocol prerequisites before any feature-set update. Validate convergence in each direction.

# Part 4 --- Recovery Readiness

## 6. Gate

Record the maximum tolerated loss of recent data (RPO) and maximum service interruption (RTO). Check the last usable capture, all shard files, access to decryption material, restore duration and business validation results. Rehearse recovery into an isolated, compatible database. A standard Redis Software import erases its target's existing contents. Never point a rehearsal at a live database.

For a rebuildable cache, document the authoritative source, bounded warm-up rate, source headroom and measured rebuild time. For authoritative data, require evidence of a recoverable copy and a plan for subsequent valid writes. Replication alone can propagate a logical error.

# Part 5 --- Capacity Gate

## 7. N-1

Evaluate the topology at its smallest planned size. Check quorum and whole-shard placement separately. Use Chapter 41 to verify eligible RAM, replica separation, temporary storage, endpoint placement, reconnect demand and peak CPU and network utilization. Ensure migration and full synchronization fit alongside application traffic.

If one node is already unavailable, a second planned disruption changes the fault model. Hold the change until health is restored or a newly reviewed plan covers the actual topology. A functioning endpoint alone cannot establish recovery capacity.

# Part 6 --- Workload Window

## 8. Avoid Known Peaks

Check the window against data synchronization, backups, campaigns, scheduled releases, staffing and maintenance in dependent systems. Include a recovery reserve based on rehearsal. If 40 minutes remain, the next step including stabilization takes 25 minutes and recovery requires 20 minutes, stop. The plan is five minutes short. Reassess after every step.

# Part 7 --- Change Isolation

## 9. One Risk at a Time

Freeze unrelated database configuration, automation, certificate rotation and routing changes during the cluster upgrade. Confirm that scheduled jobs or reconcilers cannot introduce a conflicting change. Preserve monitoring and backup protection. Record any necessary dependency change as a separate reviewed step with its own validation.

# Part 8 --- Go / No-Go

## 10. Required PASS Conditions

The change owner reviews the following conditions against evidence for this exact environment and transition. Missing, stale or contradictory evidence blocks progression.

- [ ] Each software hop and database transition is documented and supported.
- [ ] Clients, modules, security, ports and platform dependencies passed rehearsal.
- [ ] Health checks pass for all nodes, shards and endpoints. No conflicting incident is open.
- [ ] Required redundancy, quorum and synchronization are healthy.
- [ ] A usable recovery point or approved rebuild path meets the agreed objectives.
- [ ] Failure capacity and temporary migration overhead are covered.
- [ ] Monitoring is current and the alert path works.
- [ ] Operators, application validators and the recovery owner are available.
- [ ] Approval covers the exact scope, method, window and stop conditions.

Recalculate the remaining window separately. Section 19 provides an offline exercise. Only the designated owner can authorize execution.

# Part 9 --- Rolling Maintenance

## 11. Principle

Choose the Redis Software procedure that matches the work. Keep the release-specific guide open during rehearsal and execution.

| Method | Sequence | Critical check |
| --- | --- | --- |
| In-place software upgrade | Start with the **cluster management primary**, then upgrade one node at a time. Keep the installation path and user unchanged. | Run rlcheck and inspect node, shard and endpoint status before and after each node. Processes restart and connections can drop. |
| Rolling upgrade with an extra node | Join one new node running the supported target, update DNS where used, promote the first new node to cluster primary as documented, then retire one eligible older node. Repeat under the vendor procedure. | Verify the joined node, leadership, placement and replica health before retiring capacity. An old node still serving as cluster primary must be demoted before removal. |
| Rolling upgrade by replacement | Follow the documented remove, replace and rejoin sequence for one eligible node. Verify DNS and transfer cluster leadership to the first new node as required. | Prove the cluster can operate at reduced size before removal. Confirm identity and full health after rejoining. |
| OS or hardware maintenance | Use the separate maintenance-mode workflow when applicable. Verify migrations, endpoint relocation and quorum before taking a node offline. | The placement snapshot records configuration. It cannot recover application data. Check all other nodes independently. |

Redis's cluster software upgrade prerequisites require maintenance mode to be **off**. If it is active, establish why and resolve the earlier work safely before starting. Never clear a maintenance state merely to pass a check.

For a database version change, schedule a separate step on a fully operational cluster. Replication can permit a failover during restart. With persistence and no replica, plan for unavailability while data reloads. Disclose the expected interruption to application owners.

# Part 10 --- Client Reconnect

## 12. Validate

Measure existing pools and new connections independently. Record DNS resolution, TLS handshake, authentication, connection acquisition, retry attempts, timeouts and final user outcomes. Confirm that a fresh session reaches the correct database with the expected role.

Use finite deadlines, capped reconnects and jitter. A disconnected client may have submitted a write whose reply was lost. Reconcile its operation ID against an independent record before retrying a non-idempotent operation. Keep acknowledged, rejected and uncertain outcomes separate.

# Part 11 --- Post-Step Validation

## 13. Check

After each step, record the observed build and compare the topology against the planned intermediate state. Capture rlcheck results and the supported status views again. Stop if any required node, shard or endpoint is unhealthy, an expected participant is missing, a replica cannot catch up or the monitoring window is incomplete.

Compare application error fraction, P99, completed throughput, queue depth, pool wait and reconnects at matched demand. Validate persistence and replication independently. Run approved business checks and reconcile uncertain writes. Record the next decision and owner.

# Part 12 --- Stabilization

## 14. Do Not Rush

Example acceptance policy for a rehearsal at representative demand. Require three consecutive five-minute windows with at least 10,000 eligible requests each, errors at or below 0.1%, P99 at or below 10 ms, no growing queue and all required replicas healthy. Adapt thresholds to the service's actual objectives before the change.

At 10,000 requests, 11 failures breach the example allowance of ten. Two good windows followed by that breach require investigation and a fresh stable interval. Low traffic or missing samples leave the result unverified. Include this observation time in the step budget.

# Part 13 --- Rollback vs Roll-Forward

## 15. Decide Before Change

| Situation | Decision |
| --- | --- |
| Client regression with an unchanged compatible database | Roll back the reviewed client configuration or release on a canary, then retest. |
| A component is already upgraded and cluster health is uncertain | Pause subsequent work. Preserve logs and the version map. Obtain the supported recovery procedure for that exact state. |
| A documented forward fix is available | Recheck prerequisites, authority, recovery reserve and client behavior before proceeding. |
| Data is missing or inconsistent | Protect current state, control writes, recover in isolation and reconcile before cutover. |

Do not assume an in-place software downgrade, database format reversal or package reinstall is supported. Document the last reversible action and who can authorize recovery. When the release guide gives no safe path, escalate to Redis support with sanitized evidence.

# Part 14 --- Writes During Window

## 16. RPO Implication

Suppose a validated backup captured data at 01:00, the change began at 01:20 and the service stopped accepting writes at 01:35. Restoring that backup alone exposes up to 35 minutes of change history. A 15-minute RPO cannot be demonstrated with this copy alone. Identify a later verified recovery point or prove continuous replay through at least 01:20, then verify actual business records.

For single-writer cutover, prevent concurrent writes to the old and recovered copies. After the recovered side accepts new writes, reversing DNS alone can lose those changes. Follow Chapter 36 for reconciliation and failback.

# Part 15 --- Kubernetes / Cloud

## 17. Additional Dependencies

For Redis Enterprise for Kubernetes, verify the distribution, operator and component versions remain supported throughout. The documented order is **operator → Redis Enterprise cluster (REC) → databases (REDB)**. Follow the installation-specific Helm, manifest or OperatorHub procedure for CRDs. Review automatic REC upgrades before starting. For user-defined modules, the referenced guide calls for disabling automatic REC upgrade before the operator step and declaring the modules in the REC before database upgrade.

Check operator reconciliation, license state, pod placement, disruption budgets, persistent volume attachment and spare schedulable capacity. Do not apply host installer steps inside managed pods. For self-managed Redis on cloud VMs, verify instance quota, disk attachment, DNS, network rules and provider events. Redis Cloud uses its own managed maintenance process.

# Part 16 --- Observability

## 18. Mark the Change

Record UTC markers for the start, each component change, promotion, reconnect spike, return to service and restoration of redundancy. Save queries, units, time ranges and traffic counts. Verify metrics from the upgraded components, not just dashboard availability. If collection fails, hold the next step, use independent probes for impact and follow Chapter 40's monitoring runbook.

# Part 17 --- Hands-On Lab

## 19. Nonproduction Exercise

### Offline readiness exercise

The following Python example compares proposed build transitions with a manually reviewed list. A, B and C are fictional build IDs. The function cannot verify the vendor matrix, inspect a cluster, establish evidence freshness or authorize execution. Use true only for independently verified conditions.

```python
REQUIRED = (
    "path", "compatibility", "health", "redundancy", "recovery",
    "capacity", "monitoring", "staffing", "change_approval",
)


def review(path, reviewed_hops, checks, remaining_min, step_min, reserve_min):
    if not isinstance(path, (tuple, list)) or len(path) < 2:
        raise ValueError("specify source and target builds")
    if any(type(x) is not str or not x.strip() for x in path):
        raise ValueError("invalid build identifier")
    if len(set(path)) != len(path):
        raise ValueError("repeated build")
    if any(type(x) is not int or x < 0
           for x in (remaining_min, step_min, reserve_min)):
        raise ValueError("invalid minutes")
    if step_min == 0 or reserve_min == 0:
        raise ValueError("estimate the step and recovery reserve")
    if set(checks) - set(REQUIRED):
        raise ValueError("unknown check")
    blockers = [k for k in REQUIRED if checks.get(k) is not True]
    for start, end in zip(path, path[1:]):
        if (start, end) not in reviewed_hops:
            blockers.append(f"unverified hop {start} to {end}")
    if remaining_min < step_min + reserve_min:
        blockers.append("insufficient window")
    return blockers


if __name__ == "__main__":
    # Synthetic build labels and results only.
    hops = {("A", "B"), ("B", "C")}
    evidence = dict.fromkeys(REQUIRED, True)
    evidence["redundancy"] = None
    print(review(["A", "C"], hops, evidence, 40, 25, 20))
```

Expected blockers are missing redundancy evidence, an unverified A-to-C hop and insufficient window time. A supported route through B cannot establish direct A-to-C support. Try the route through B with verified redundancy and 45 minutes left for a 25-minute step and 20-minute reserve. An empty list means only that these inputs passed. Reassess the remaining time before each new component.

### Isolated rehearsal

1. Prepare a disposable topology with synthetic data, isolated endpoints and a named recovery owner. Record versions and select the matching procedure.
2. Verify a restore or approved rebuild and complete the checks in section 10. Establish representative traffic and save an external ledger of synthetic marker values and acknowledged writes.
3. Rehearse one approved step. Record client reconnects, application errors, throughput, latency and the time taken to restore redundancy.
4. Verify all marker values, observed builds and placement. Apply sections 13–14. Record the decision and any unverified outcomes.
5. Restore or retire the dedicated fixture safely. Preserve sanitized evidence. Never depend on a downgrade for cleanup.

# Part 18 --- Failure Injection

## 20. Ten Scenarios

Use synthetic records first. Avoid installing unsupported releases or causing outages to demonstrate a failure.

| Scenario | Evidence | Expected decision |
| --- | --- | --- |
| 1. Unsupported hop | Only intermediate transitions documented | Block and verify each hop |
| 2. Client incompatibility | Canary cannot decode a module reply | Hold and test a compatible client or protocol |
| 3. Insufficient capacity | No eligible replica host | Stop before removing capacity |
| 4. Reconnect storm | Retries rise as successful throughput falls | Cap retries and retest fresh pools |
| 5. Replica behind | Link returns without progress | Hold until synchronization is verified |
| 6. Storage pressure | Persistence error or insufficient staging space | Protect durable state and restore headroom |
| 7. Monitoring gap | Required target disappears | Pause progression and use independent probes |
| 8. Credential or certificate regression | Only fresh sessions fail | Isolate trust and authentication without relaxing controls |
| 9. Platform failure | Replacement pod cannot attach storage | Preserve volumes and resolve platform dependencies |
| 10. Rollback unavailable | Mixed-version step fails beyond reversal point | Escalate for a supported forward fix or recovery |

Record detection time, decision owner, observed result and evidence required to resume. A tabletop decision is separate from live rehearsal.

# Part 19 --- Troubleshooting

## 21. Change Failure Matrix

| Symptom | First comparison | Resume after |
| --- | --- | --- |
| Application errors | Client version, RESP, TLS, ACLs and endpoint | Fresh sessions pass business and access checks |
| High P99 | Pool wait, retry rate, shard latency, CPU and storage | Matched demand meets stability limits |
| Replica unhealthy | Link, progress, placement and available RAM | Expected copies are synchronized |
| Node absent | Build, startup logs, disk, network and membership | Supported recovery restores expected topology |
| Monitoring missing | Target list, scrape errors and last sample | Required metrics and alert delivery are current |
| Data mismatch | Backup identity, marker ledger, expiry and pending writes | Application owner reconciles differences |

# Part 20 --- Production Runbooks

## 22. Pre-Change

1. Assign the change lead, operator, validator and recovery owner. Confirm scope, UTC window and escalation route.
2. Capture inventory, review every path footnote and select one method. Verify recovery, quorum, placement and capacity.
3. Check telemetry and conflicting work. Record the section 10 decision with evidence and time remaining. Hold on unresolved conditions.

## 23. Rolling Change

1. Reconfirm component identity, leadership, build and eligibility immediately before acting.
2. Apply only the next approved vendor step. Record start time, status and operation ID.
3. Verify the expected intermediate state, new client sessions, application correctness and restored redundancy.
4. Complete stabilization and recalculate the recovery reserve. Advance only after an explicit decision.

## 24. Failed Step

1. Stop subsequent work. Avoid interrupting an active installer or migration without supported guidance.
2. Protect users and preserve the version map, logs and timeline. Escalate immediately if quorum, authority or durability is uncertain.
3. Identify the last completed action. Use section 15 to select the supported response. Control writes and preserve both histories during recovery.
4. Verify the result independently. Require a new go/no-go decision. If deferred, record an owner and supported deadline for resolving the intermediate state.

## 25. Client Regression

1. Compare a failing client with a known-good control using the same endpoint and synthetic operation.
2. Isolate DNS, TLS, authentication, permissions, protocol negotiation and decoding. Identify the first failure before retry amplification.
3. Apply a tested client fix or restore a compatible client configuration on a canary. Keep access controls enabled.
4. Verify fresh sessions, existing pools and actual application behavior. Reconcile ambiguous writes before wider rollout.

## 26. Post-Change

1. Reconcile final node builds, database compatibility versions, modules, endpoints and participating clusters.
2. Confirm representative traffic, replica placement, persistence and backlog clearance. Record service recovery and restored redundancy separately.
3. Validate the next applicable backup and the alert path. Keep pending protection checks open with an owner.
4. Resume paused automation in stages. Record exceptions, remediation dates and lessons for the next rehearsal.

# Part 21 --- Change Record Template

## 27. Record

| Change record | Evidence |
| --- | --- |
| Authority | Change ID, environment, approver, owners, UTC window and escalation route |
| Route | Source, target, intermediate builds, method, matrix date and footnotes |
| Dependencies | Database version, modules, clients, protocol, security and platform tests |
| Recovery | Verified capture, restore or rebuild evidence, replay boundary, RPO and RTO |
| Capacity | Quorum, eligible placements, spare capacity and temporary space |
| Decision | Outstanding checks, remaining time, step duration, reserve and last reversible action |
| Step log | Actual build, UTC timestamps, error fraction, P99, throughput, health and next decision |
| Closure | Data reconciliation, redundancy, backup, alert delivery and follow-up owners |

Use restricted evidence references. Exclude credentials and customer data.

# Part 22 --- Production Acceptance

## 28. Checklist

Attach evidence for live checks. Keep simulations, deferred items and inapplicable checks separate.

- [ ] Exact versions inventoried.
- [ ] Supported path verified.
- [ ] Client/module compatibility tested.
- [ ] Backup and restore evidence current.
- [ ] N-1 capacity proven.
- [ ] Peak windows reviewed.
- [ ] Monitoring healthy.
- [ ] Go/no-go completed.
- [ ] Rolling procedure rehearsed.
- [ ] Reconnect behavior tested.
- [ ] Rollback/roll-forward/recovery decision documented.
- [ ] Ten failure scenarios reviewed.
- [ ] Post-change validation completed.
- [ ] Evidence retained.

# 29. Key Takeaways

Use these decisions to check your understanding.

1. **The cluster hop is supported, but a database version is incompatible.** Hold the hop and plan a separately supported database transition.
2. **New sessions fail while old pools work.** Pause and investigate the fresh connection path.
3. **Users have recovered but a replica is rebuilding.** Record service recovery and wait for the required redundancy.
4. **The next step would consume the recovery reserve.** Stop at a supported checkpoint and obtain a revised plan.

# 30. References

Use the release selector and installation method that match the deployment. Record the date of the compatibility review.

- [Supported Redis Software upgrade paths](https://redis.io/docs/latest/operate/rs/references/upgrade-paths/)
- [Cluster prerequisites and upgrade methods](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-cluster/)
- [Database versions and upgrade procedure](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-database/)
- [Active-Active upgrade coordination](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-active-active/)
- [Module upgrade requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules/upgrade-module/)
- [Redis Software lifecycle](https://redis.io/docs/latest/operate/rs/installing-upgrading/product-lifecycle/)
- [rladmin status reference](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [Import behavior and target data safety](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Kubernetes upgrade sequence](https://redis.io/docs/latest/operate/kubernetes/upgrade/)
- [Operator and REC upgrade prerequisites](https://redis.io/docs/latest/operate/kubernetes/upgrade/upgrade-redis-cluster/)
- [Maintenance mode for OS and hardware work](https://redis.io/docs/latest/operate/rs/clusters/maintenance-mode/)

# Next Chapter

[Chapter 43 — Redis Enterprise Automation, APIs, CLI & Infrastructure-as-Code Engineering](43-redis-enterprise-automation-api-cli-iac-engineering.md)
