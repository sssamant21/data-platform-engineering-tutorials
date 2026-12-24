# Chapter 47 — Redis Enterprise Database Lifecycle, Provisioning & Configuration Engineering

[← Previous · 46](46-redis-enterprise-cloud-infrastructure-networking-storage-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 48 →](48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 7 — Platform, Cloud & Database Service Operations\
**Level:** Advanced → Production Database Service Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators, Service Owners\
**Lab type:** Service request, workload classification, provisioning, configuration baseline, validation, resize/change, migration preparation, drift review, decommission, failure injection, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

A Redis Enterprise database has a lifecycle:

```text
request -> classify -> design -> provision -> validate -> operate
        -> change/resize -> migrate if needed -> retire
```

This chapter standardizes that lifecycle so databases do not become unowned, inconsistently configured, oversized, insecure, or impossible to retire safely.

This chapter follows a standard, single-region Redis Software database from request to retirement. Use the product-specific workflow for Active-Active, Redis Cloud or an operator-managed database. The worked example uses a synthetic session service with a private endpoint. Keep production approval separate from technical provisioning.

# 2. Service Request

Require:
```text
owner
application/use case
environment
criticality
cache vs durable state
peak workload
dataset/growth
RPO/RTO
security classification
regional requirements
```

For a session service, ask what happens to an authenticated user after a lost session. Agree on whether reauthentication is acceptable, which system owns identity and whether a restored session could override a later revocation. Capture those answers before choosing persistence.

# Part 1 --- Workload Classification

## 3. Identify the Role

Classify cache, session/state, rate limiting, Streams/messaging, search/query, or other supported workload. Do not apply one configuration template to every use case.

| Role | Question to resolve | Evidence to collect |
|---|---|---|
| Rebuildable cache | Can the origin handle a cold cache? | Origin load and latency during a controlled refill |
| Session store | What happens when a write fails or a key expires? | Safe reauthentication and failed-write handling |
| Rate limiter | Can a missing counter admit excess traffic? | Explicit fail-open or fail-closed policy and boundary tests |
| Streams | Can a consumer replay or deduplicate events? | Retention, pending entries and recovery results |
| Search | Can the index be rebuilt in time? | Source integrity, rebuild duration and memory peak |

# Part 2 --- Service Tier

## 4. Record

Define availability, support, recovery, maintenance, and escalation expectations.

Record the service level objective, service owner, responding team and incident route. Define the recovery point objective (RPO) as the acceptable loss window and the recovery time objective (RTO) as time from disruption to verified service recovery. Set separate targets for a node failure and loss of a region.

# Part 3 --- Topology Selection

## 5. Decide

Use requirements to select replication, persistence, shards, failure domains, Active-Active where justified, and Kubernetes/cloud placement. Reference Chapters 35–37 and 45–46 for deep engineering.

For the session example, require a replica for each primary and verify that each pair occupies distinct failure domains. Confirm quorum after the proposed loss. Check endpoint placement and client reconnect behavior separately. Replication alone cannot establish zero data loss or recover a mistakenly deleted session.

# Part 4 --- Capacity Input

## 6. Use Chapter 41

Provisioning inputs include peak ops/sec, value sizes, dataset, connections, growth, hottest-shard risk, persistence overhead, and failure headroom. Do not recreate a second capacity methodology here.

**Memory example.** A standard replicated Redis Software database limit covers the primary and replica shards together. A 3 GiB resident primary dataset and one equal replica already consume 6 GiB before additional overhead. An 8 GiB total limit leaves at most 2 GiB for growth and overhead under those assumptions. If primary data reaches 4 GiB, both copies consume the entire limit. Revisit sizing before then.

Keep database allocation, measured resident usage and remaining host capacity separate. Check buffers, fragmentation, persistence peaks, placement and recovery reserves. Do not double-count a replica already included in a reported total. Confirm units at the UI or API boundary. The REST API memory_size field is in bytes.

# Part 5 --- Configuration Baseline

## 7. Record

```text
database name
endpoint
memory limit
shards
replication
persistence
eviction policy
TLS/auth
backup
maintenance
monitoring
owner/tags
```

Capture the approved values before provisioning, then record observed values and timestamps. Bind both to the cluster identity, database UID, release and change record. Distinguish primary shard count from total copies. Treat endpoint and UID as assigned outputs on creation. Store secret references only.

# Part 6 --- Naming and Metadata

## 8. Standardize

Names and tags should make environment, service, owner, and cost allocation discoverable without placing secrets or sensitive data in names.

For example, use `session-lab-47` and record the owning team and cost center in the service inventory if native tags are unavailable. A reused display name is insufficient to authorize a change.

# Part 7 --- Eviction Policy

## 9. Match Semantics

Choose eviction behavior according to whether data is rebuildable and how the application behaves under memory pressure. Validate with workload tests.

- `noeviction` preserves existing keys against memory-pressure eviction. Writes requiring additional memory can fail. Handle this explicitly and avoid retry loops. TTL expiry still applies.
- `allkeys-lru` can evict even keys without a TTL. Use it only when any eligible key can be reconstructed.
- `volatile-lru` chooses among keys with an expiry. If none qualify, memory-growing writes can fail.

For the example, premature session eviction is unacceptable. Select `noeviction`, set session lifetime deliberately and test that a rejected write never produces a successful login. Confirm policy support for the database type and version.

# Part 8 --- Persistence

## 10. Match Recovery Requirement

Select persistence only after classifying acceptable data loss, restart/recovery behavior, storage impact, and workload semantics.

Compare snapshot checkpoints with append-only file (AOF) recovery using the same peak workload. Measure acknowledged writes missing after recovery and the time to restore usable service. A configured interval alone cannot prove the RPO. For session recovery, validate expiry and revocation against the authoritative identity system before admitting traffic.

# Part 9 --- Backup

## 11. Configure Where Required

Define schedule, retention, destination, encryption, monitoring, owner, and restore-test requirement.

For backup-based recovery, verify that the newest usable recovery point meets the required loss window. Restore into a new, isolated target. Check representative records, TTLs and application behavior. If rebuild replaces restore, record the approved alternative and test its duration.

# Part 10 --- Security

## 12. Provision

Use service identities, least privilege, TLS, secret management, and network controls from Chapter 38.

Separate provisioning privileges from application access. Scope commands and key patterns by role. Permit only the application network to reach the designated database listener. Maintain a separate restricted administration path. Keep credentials out of manifests, shell history, evidence and logs.

# Part 11 --- Endpoint and Connectivity

## 13. Validate

Test DNS, routing, firewall/network policy, TLS trust, authentication, client library, timeout, pooling, and reconnect behavior.

Use the assigned database hostname and port from the verified cluster record. From the application network, resolve the name, check TCP, verify the certificate chain and hostname, then authenticate. Confirm a permitted operation and an expected denial using a harmless test in the lab. Repeat with a new connection after rotation.

# Part 12 --- Observability Onboarding

## 14. Before Production

Register dashboards, alerts, SLO/SLI where used, ownership, and runbook links.

Correlate request latency and errors with connections, used memory, evictions, rejected writes, replication health and persistence results. Test alert delivery and response ownership before routing traffic.

# Part 13 --- Provisioning Through Automation

## 15. Preferred

Use approved UI/API/IaC workflows from Chapter 43. Automation should read current state, compare desired state, apply controlled changes, verify, and record evidence.

**Provisioning walkthrough for a standard database**

1. Verify the cluster, version, free capacity and change authorization. Check for an existing database or an in-flight request. Stop on an ambiguous match.
2. In Cluster Manager, open Databases and start database creation. Review the database name, memory limit, Redis version and required capabilities. Inspect advanced options for the installed release.
3. Match sharding, replication, placement, persistence, eviction and access controls to the approved record. Keep application routing disabled while completing any settings available only after creation.
4. Submit once. Track completion and inspect the database on the intended cluster. If the request times out, reconcile the existing operation and inventory before considering another submission.
5. Record the assigned UID, endpoint and effective configuration. Verify security, recovery and monitoring before functional testing. Never deploy an API payload copied from an unredacted inventory response.

For Kubernetes, use the declared RedisEnterpriseDatabase (REDB) resource and its owning deployment process. Check reconciliation status before proceeding. Removing a managed REDB can delete the backing database.

# Part 14 --- Post-Provision Smoke Test

## 16. Validate

```text
verify target and resolve endpoint
connect TCP
validate TLS chain and hostname
authenticate and verify permitted commands
SET NX EX, GET and TTL on a disposable key in an approved lab
application connectivity
metrics
alerts
replication
persistence
backup configuration
```

For an approved disposable lab, use the [Chapter 11 TLS helper](./11-ttl-expiration-cache-freshness-engineering.md) saved as `ttl_connection.py` with its documented redis-py environment. Configure REDIS_HOST, REDIS_PORT, REDIS_CA and REDIS_USER for the verified database endpoint. The helper checks TLS and PING and prompts for confirmation and a password. Permit PING and scope SET, GET and TTL to `tutorial:chapter47:*`. Do not broaden a read-only production role for this test.

```python
from secrets import token_hex


def smoke(client):
    key = "tutorial:chapter47:" + token_hex(16)
    value = token_hex(16).encode()
    if client.set(key, value, nx=True, ex=120) is not True:
        raise RuntimeError("marker creation unconfirmed")
    if client.get(key) != value:
        raise RuntimeError("marker mismatch")
    remaining = client.ttl(key)
    if type(remaining) is not int or not 0 < remaining <= 120:
        raise RuntimeError("invalid expiry")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH47 LIFECYCLE LAB")
    try:
        smoke(client)
    finally:
        client.close()
    print("Marker and expiry verified")
```

Use a primary-routed connection. Allow the marker to expire even on an interrupted run. Stop on an unexpected result or timeout. This verifies a single write, read and expiry setting. Failover, restored data and alert delivery require separate evidence.

# Part 15 --- Performance Qualification

## 17. Before Production

Run representative load sufficient to validate latency, throughput, connection budget, shard behavior, memory headroom, and required failure capacity.

Replay synthetic requests with realistic key skew, value sizes and connection reuse. Record the test window and compare client p99, failed writes and throughput to agreed limits at peak and during an approved failure drill. Stop at the defined safety thresholds.

# Part 16 --- Operational Readiness

## 18. Gate

Complete Chapter 44 governance/ORR evidence and Chapter 48 production-readiness gate before go-live.

A successful smoke test permits further qualification only. Attach the capacity decision, effective configuration, application results, recovery evidence and reviewer decision to the operational readiness review (ORR). Missing evidence leaves the affected gate pending.

# Part 17 --- Configuration Drift

## 19. Detect

Compare actual vs approved state for capacity, replication, persistence, eviction, security, backup, monitoring, and metadata. Investigate before auto-remediation.

Compare the same scope and units. For example, 8 GiB equals 8,589,934,592 bytes. A string containing the word false must never be treated as an enabled Boolean. Section 27 uses a strict local record to demonstrate these checks. Keep security, monitoring and backup evidence in separate controls when the database response omits them.

# Part 18 --- Resize

## 20. Workflow

Baseline → forecast → choose change → confirm recovery/failure headroom → execute supported resize → validate application/Redis → update inventory.

Before a decrease, verify current usage, expected growth and peak recovery demand against the lower limit. Hold the change if it could force eviction or reject required writes. Reverting a memory limit cannot recover evicted data. Check whether the release supports the proposed direction and prepare a tested recovery path.

# Part 19 --- Shard Change

## 21. Caution

Resharding/rebalancing may create CPU, memory, network, and recovery pressure. Test and monitor the exact supported workflow.

Identify multi-key commands, scripts and transactions that require key colocation. Exercise them with representative keys under the target shard layout. Check both hot keys and large keys. Adding shards cannot split the workload of a single hot key across primary shards.

# Part 20 --- Persistence / Eviction Change

## 22. Treat as Behavior Change

These settings can alter latency, storage, data survival, and application failure behavior. Use formal change control.

Change one behavior at a time where possible. Capture write errors and eviction counts before and after a policy change. For persistence changes, check disk reserve, verify a successful persistence cycle and repeat the recovery test.

# Part 21 --- Endpoint / Certificate / Secret Change

## 23. Client Impact

Inventory consumers, overlap credentials/trust where supported, validate reconnect, monitor failures, then retire old material.

Use a canary client with a fresh connection. Existing pools can mask invalid replacement credentials. Keep the previous path available during the approved overlap unless an incident requires immediate revocation.

# Part 22 --- Tenant / Workload Migration

## 24. Prepare

Document source, target, compatibility, data-copy method, dual-write/replay if used, validation, cutover, rollback, and cleanup. Detailed migration engineering is reserved for Chapter 52.

Assign one authoritative writer at cutover. Record the final synchronization boundary, validate representative values and remaining TTLs, then switch traffic in stages. If the target accepts new writes, reconcile them before routing back. A DNS reversal alone can lose changes.

# Part 23 --- Decommission

## 25. Safety Gate

Never delete solely because a ticket says unused. Verify application traffic, dependencies, owner approval, retention, recovery requirements, DNS/secrets/automation, and observation window.

Redis Software deletion removes both configuration and data. Identify scheduled jobs, standby clients, stream consumers, automation and external integrations. Require a representative observation window and approval from the service owner, data owner and change authority under local policy. Stop for unresolved legal holds or unknown traffic.

# Part 24 --- Decommission Procedure

## 26. Steps

1. Match the approved cluster, database UID, name and endpoint. Confirm who owns the deployment and identify consumers and scheduled jobs.
2. Confirm retention, disposal and recovery decisions. Preserve the configuration record and verify access to any required recovery copies.
3. Move or stop clients under the approved plan. Observe through a representative business cycle. Investigate reconnects and failed attempts as well as successful operations. Keep monitoring active.
4. If traffic returns, pause retirement and verify write ownership before any rollback. Reconcile data before restoring an old writer.
5. After final writes, verify any required final backup and recovery evidence. Obtain a second target check and confirm deletion authorization immediately before removal.
6. Use the supported workflow for the owning control plane. Prevent unintended recreation by automation. Confirm the intended database is gone and neighboring services remain healthy.
7. Retire only dedicated credentials, routes, DNS, alerts and automation. Verify there are no orphaned charges. Record evidence and any retained backup disposal dates.

# Part 25 --- Hands-On Lab

## 27. Lifecycle Exercise

**Offline exercise.** Save the Python example as `drift47.py` and run it with Python 3. The dictionary represents selected, normalized inventory fields for a fictional database after creation. It is a local exercise and cannot be submitted as a Redis API request. The baseline requires a finite limit.

```python
BASELINE = {
    "cluster": "training-east",
    "uid": 47,
    "name": "session-lab-47",
    "memory_bytes": 8 * 1024**3,
    "replication": True,
    "eviction": "noeviction",
}


def compare(observed):
    if type(observed) is not dict or set(observed) != set(BASELINE):
        return "HOLD_SCHEMA"
    for field, expected in BASELINE.items():
        if type(observed[field]) is not type(expected):
            return "HOLD_SCHEMA"
    if any(observed[k] != BASELINE[k] for k in ("cluster", "uid", "name")):
        return "HOLD_IDENTITY"
    if observed["memory_bytes"] <= 0 or not observed["eviction"].strip():
        return "HOLD_POLICY"
    drift = sorted(k for k in BASELINE if observed[k] != BASELINE[k])
    return "REVIEW " + ", ".join(drift) if drift else "MATCH"


if __name__ == "__main__":
    print(compare(BASELINE.copy()))
    print(compare(dict(BASELINE, replication=False, memory_bytes=6 * 1024**3)))
    print(compare(dict(BASELINE, uid=48)))
```

Expected output

```text
MATCH
REVIEW memory_bytes, replication
HOLD_IDENTITY
```

The second record has lost replication and has a smaller limit. Block release and investigate both changes. The third record belongs to a different database. Stop before planning any change. MATCH applies only to these fields. Record the evidence time, configuration source and remaining controls separately.

**Optional live exercise in a disposable environment**

1. Obtain an approved lab allocation, synthetic workload and recovery plan. Complete the templates in sections 36–37 using actual values. The synthetic UID and capacity above are examples only.
2. Follow section 15 and capture the observed baseline. Verify TLS and the section 16 marker, then correlate the activity with monitoring.
3. Plan one supported capacity increase within the lab budget. Verify spare capacity before applying it. Compare pre-change and post-change evidence. Investigate any change beyond the approved field.
4. Repeat the smoke test and verify replica health, latency and alerts. If checks fail, pause and use the approved recovery plan. Do not automatically shrink the limit.
5. Apply section 26 only to the approved disposable service. Preserve redacted evidence. Mark any unexecuted step pending.

# Part 26 --- Failure Injection

## 28. Ten Scenarios

Change one assumption at a time on paper. Do not disable replication, security or backups on a serving database.

| Scenario | Stop condition and evidence needed to resume |
|---|---|
| Missing owner | Hold the request until a named owner and escalation route are verified. |
| Wrong eviction policy | Verify the approved policy and repeat memory-pressure handling tests. |
| Insufficient memory | Recalculate all copies and overhead, then retest peak usage. |
| Missing replication | Confirm actual replica health and placement before accepting traffic. |
| Recovery point too old | Verify a newer usable copy and a timed recovery meeting both objectives. |
| TLS trust failure | Correct the name or trust chain and repeat a verified handshake. |
| Monitoring absent | Demonstrate alert delivery and acknowledgement. |
| Unexpected configuration change | Identify the controlling source and verify a reviewed correction. |
| Resize without failure capacity | Postpone until capacity and placement checks pass. |
| Client still connects during retirement | Identify the consumer, move it and restart observation. |

# Part 27 --- Troubleshooting

## 29. Matrix

| Symptom | Investigate |
|---|---|
| cannot connect | DNS/network/TLS/auth/endpoint |
| latency after provision | workload, shard, client, infrastructure |
| memory pressure | sizing, TTL, eviction, value size |
| drift | manual change, automation, emergency change |
| resize regression | capacity movement, recovery, client behavior |
| cannot retire | unknown dependency, retention, owner |

# Part 28 --- Production Runbooks

## 30. Provision

The platform engineer verifies scope and approval, follows section 15 and records the assigned database identity. Keep routing disabled until the application owner verifies behavior and the release authority accepts the evidence. Use section 35 for ambiguous outcomes.

## 31. Resize

The DBRE records load, free memory, shard placement and recovery margins before the change. Apply one approved change and watch client errors, p99, resource saturation and replication. Stop on unexpected movement, lost redundancy or a breached limit. Verify stability through the agreed observation window before updating the baseline.

## 32. Configuration Drift

The platform owner checks the cluster and UID before comparing values. Trace the change to the operator, infrastructure code, manual action or incident record. Preserve an authorized emergency mitigation until reviewed. Correct the authoritative source and verify convergence from a fresh read.

## 33. Credential/Endpoint Change

The application lead tests a new connection with the replacement identity and endpoint. Shift a small cohort, inspect connection failures and verify all consumers before revoking the old path. On failure, pause and return to the previous trusted path only if still authorized and safe.

## 34. Decommission

The service owner and operator execute section 26 with separate target verification. Stop if retention evidence is missing, any consumer remains or the target identity changes. After deletion, escalate unexpected loss through the recovery procedure. Recreating an empty database does not restore data.

## 35. Failed Provision

Keep traffic disabled. Save the sanitized request ID, timestamp, target and error. Check task status and inventory for partial creation. Reconcile an existing resource before retrying. If state remains uncertain, escalate to the platform owner. Require separate approval for destructive cleanup. Repeat security and functional checks after repair.

# Part 29 --- Templates

## 36. Database Request

```text
Service:
Owner:
Environment:
Use case:
Criticality:
Peak workload:
Dataset/growth:
Connections:
RPO/RTO:
Security classification:
Region:
Requested date:
```

## 37. Configuration Baseline

```text
Cluster / database name / UID:
Version and deployment model:
Change ID / source revision / observation time:
Approved and observed values for each field:
Endpoint / TLS hostname / port:
Total memory limit in bytes:
Primary shards / replicas / placement:
Replication:
Persistence:
Eviction:
Backup:
TLS/auth:
Monitoring:
Owner:
Tags:
```

# Part 30 --- Production Acceptance

## 38. Checklist

Record evidence, reviewer and date for each item. Document approved exclusions. A tabletop review cannot satisfy a required live drill.

- [ ] Owner/use case defined.
- [ ] Workload classified.
- [ ] Service tier defined.
- [ ] Topology approved.
- [ ] Capacity model referenced.
- [ ] Failure headroom validated.
- [ ] Configuration baseline recorded.
- [ ] Security validated.
- [ ] Backup/recovery configured as required.
- [ ] Connectivity/client behavior tested.
- [ ] Observability onboarded.
- [ ] Smoke test passed.
- [ ] Representative load test passed.
- [ ] ORR completed.
- [ ] Drift detection defined.
- [ ] Resize procedure tested.
- [ ] Migration dependencies understood.
- [ ] Decommission procedure tested.
- [ ] Ten lifecycle failure scenarios reviewed.

# 39. Key Takeaways

Database lifecycle engineering connects request, configuration, validation, operation, change, migration, and retirement. Chapter 41 supplies the capacity model. This chapter ensures those engineering decisions are consistently applied to each database throughout its life.

# 40. References

Validate provisioning, database configuration, resize, persistence, backup, security, and deletion workflows against the exact deployed Redis Enterprise version and official Redis documentation.

- [Create a Redis Software database](https://redis.io/docs/latest/operate/rs/databases/create/)
- [Configure database settings](https://redis.io/docs/latest/operate/rs/databases/configure/)
- [Eviction policies](https://redis.io/docs/latest/operate/rs/databases/memory-performance/eviction-policy/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Database deletion](https://redis.io/docs/latest/operate/rs/databases/delete/)
- [Persistence options](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Scheduled backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Database API requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
- [BDB object and field units](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Kubernetes database controller](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Database-only roles](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
- [SET conditions and expiry](https://redis.io/docs/latest/commands/set/)

# Next Chapter

[Chapter 48 — Redis Enterprise Production Readiness, Operational Acceptance & Go-Live Engineering](./48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md)
