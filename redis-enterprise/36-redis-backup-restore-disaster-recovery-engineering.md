# Chapter 36 — Redis Backup, Restore & Disaster Recovery Engineering

[← Previous · 35](35-redis-replication-high-availability-failover-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 37 →](37-redis-enterprise-active-active-geo-distribution-multi-region-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Advanced → Production Data Protection & Disaster Recovery
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Security Engineers, Application Owners\
**Lab type:** Backup discovery, recovery-point planning, retention
design, backup isolation, encryption/access-control review, restore
validation, logical-deletion recovery, alternate-environment restore,
RPO/RTO measurement, regional/site failure modeling, DR drills, failure
injection, observability, troubleshooting, runbooks, and production
acceptance

------------------------------------------------------------------------

# 1. Objective

Chapter 34 covered persistence.

Chapter 35 covered replication, high availability, and failover.

This chapter covers the next protection layer:

``` text
backup
restore
disaster recovery
```

A simplified protection model is:

``` text
                 +--> Persistence
                 |
Redis Database --+--> Replica / HA
                 |
                 +--> Backup
                         |
                         v
                  Independent Storage
                         |
                         v
                       Restore
```

Persistence helps Redis restart.

Replication helps Redis remain available.

Backup provides recoverable historical copies.

Disaster recovery defines how the service is restored after a larger
failure.

By the end, you should be able to:

-   Explain why backup is different from persistence and replication.
-   Define backup RPO and restore RTO.
-   Design backup frequency and retention.
-   Protect backup storage.
-   Validate encryption and access controls.
-   Select a recovery point safely.
-   Restore into an isolated environment.
-   Validate restored data.
-   Recover from logical deletion/corruption.
-   Measure restore performance.
-   Design regional/site DR.
-   Define application cutover and rollback.
-   Perform DR drills.
-   Monitor backup health.
-   Troubleshoot failed backups/restores.
-   Execute production recovery runbooks.
-   Define production acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

A completed job proves only that the backup workflow reported success. Test whether a recovery identity can retrieve and decrypt the complete artifact set, restore it into a compatible isolated database, and pass application checks within the agreed time. Record separate evidence for each step.

**Import warning.** Standard Redis Software import erases existing target content. Use a new, empty recovery database. Active-Active import has separate merge and flush semantics. Merging can add imported numeric counters to existing values, so repeating an import can change results. The exercises below cover standard databases only.

------------------------------------------------------------------------

# Part 1 --- Protection Layers

## 3. Persistence

Persistence protects restart durability.

It can also persist an accidental deletion or corrupt logical state.

------------------------------------------------------------------------

## 4. Replication

Replication protects service availability by maintaining additional
copies.

It can replicate the same logical mistake.

------------------------------------------------------------------------

## 5. Backup

Backup preserves recoverable copies from earlier points in time.

This is the protection layer most relevant to:

``` text
accidental deletion
bad deployment
logical corruption
operator error
historical recovery
```

------------------------------------------------------------------------

## 6. Disaster Recovery

DR covers recovery from a larger failure such as:

``` text
cluster loss
site loss
region loss
major infrastructure failure
security incident
```

depending on the defined threat model.

------------------------------------------------------------------------

# Part 2 --- Data Classification

## 7. Start With the Data

Before designing backup, classify Redis data:

``` text
rebuildable cache
derived data
session data
queue/stream data
authoritative operational data
configuration/state
```

Different classes require different protection.

------------------------------------------------------------------------

# Part 3 --- Rebuildable Cache

## 8. Backup May Be Optional

If all Redis data can be rebuilt safely from an authoritative source,
backup may be unnecessary.

But ask:

``` text
How long does rebuild take?
Can the source survive the rebuild load?
Will cache loss cause an outage?
```

A technically rebuildable cache can still have a serious recovery
problem.

------------------------------------------------------------------------

# Part 4 --- Authoritative Data

## 9. Stronger Protection

If Redis contains state that cannot be reconstructed elsewhere, backup
and restore requirements become much stronger.

Document the authoritative source explicitly.

------------------------------------------------------------------------

# Part 5 --- Backup RPO

## 10. Recovery Point Objective

The recovery point objective (RPO) defines the maximum acceptable loss of recent history, usually in units of time. Agree on the reference event for each scenario. For sudden site loss, compare the outage time with the last recoverable business state available outside the site. For logical corruption, establish a safe cutoff before the first bad change and separately account for valid later operations.

------------------------------------------------------------------------

# Part 6 --- Restore RTO

## 11. Recovery Time Objective

RTO asks:

``` text
How long can the service remain unavailable while recovery occurs?
```

Restore time includes more than reading the backup.

------------------------------------------------------------------------

# Part 7 --- End-to-End RTO

## 12. Components

RTO is the agreed recovery time target. On one observer clock, measure elapsed time from the defined disruption to sustained application service with validation complete. Record detection, decision, selection, provisioning, transfer, loading, checks, routing and stabilization as separate milestones. Parallel phases can overlap.

If an outage begins at 09:00, import finishes at 09:35 and service passes its stability criterion at 09:52, observed recovery takes 52 minutes. A 45-minute RTO is missed by seven minutes even though import finished within the target.

------------------------------------------------------------------------

# Part 8 --- Backup Frequency

## 13. RPO-Driven

Redis Software documents scheduled intervals of 1, 4, 12 and 24 hours. Inspect **Databases → selected database → Configuration → Durability** for the configured schedule and destination. Use Export for an on-demand copy. Check each database separately.

An hourly job alone can miss a one-hour RPO. Suppose the 09:00 capture is available remotely at 09:15 and the 10:00 capture arrives at 10:15. At 10:14 the newest off-site copy is already 74 minutes old. Allow for capture duration, transfer, validation, failed runs and detection. If the required interval is shorter than supported, evaluate an independent replay source or another tested recovery mechanism.

------------------------------------------------------------------------

# Part 9 --- Backup Retention

## 14. Why Multiple Restore Points Matter

If corruption begins Monday but is detected Wednesday, keeping only
Tuesday's backup may not help.

Retention should preserve enough history to recover from delayed
detection.

------------------------------------------------------------------------

# Part 10 --- Retention Tiers

## 15. Example

An organization might define:

``` text
hourly backups: 48 hours
daily backups: 30 days
weekly backups: 12 weeks
monthly backups: 12 months
```

This is illustrative only.

Use business, legal, security, and cost requirements.

------------------------------------------------------------------------

# Part 11 --- Backup Independence

## 16. Failure Isolation

A backup stored only on the same host or failure domain as Redis may
disappear with the database.

Consider separation across:

``` text
host
cluster
account/project
availability zone
region
```

according to threat model.

------------------------------------------------------------------------

# Part 12 --- Backup Storage

## 17. Requirements

Evaluate:

``` text
durability
capacity
encryption
access control
retention
immutability where required
cross-region availability
restore throughput
cost
```

------------------------------------------------------------------------

# Part 13 --- Encryption

## 18. At Rest

Verify encryption on actual backup objects, staging disks and restored volumes. Record key identifiers and access policy references without secret values. In a regional drill, verify that the recovery identity can decrypt an approved sample without relying on access to the failed region. Retain key access for the full restore horizon.

------------------------------------------------------------------------

## 19. In Transit

Use an approved encrypted transfer method with certificate or host identity verification. Test the actual source and destination routes. Keep credentials and signed URLs out of logs, tickets and evidence. A successful transfer alone cannot establish how it was protected.

------------------------------------------------------------------------

# Part 14 --- Access Control

## 20. Least Privilege

Separate permissions where possible:

``` text
create backup
list backup
read backup
delete backup
restore backup
```

A user who operates Redis does not automatically need unrestricted
backup deletion.

------------------------------------------------------------------------

# Part 15 --- Backup Deletion Risk

## 21. Security

If one compromised credential can:

``` text
delete production
+
delete replicas
+
delete all backups
```

the recovery architecture has weak administrative isolation.

------------------------------------------------------------------------

# Part 16 --- Immutability

## 22. Where Required

Some organizations use immutable or deletion-protected backup storage to
reduce ransomware/operator-error risk.

Validate product/storage compatibility and retention requirements.

------------------------------------------------------------------------

# Part 17 --- Backup Inventory

## 23. Record

Create an independently protected inventory for each backup run. Record the cluster and database IDs, source version and modules, shard map, run ID, capture interval per shard where available, completion time, remote availability time, object versions, sizes, integrity evidence and retention dates.

Redis Software scheduled backups use compressed RDB files. Clustered databases produce a file per shard. Compare the files with the expected shard inventory at capture. Reject missing, duplicate, unexpected or mixed-run artifacts. Filename prefixes alone are unsafe identifiers because long database names can be truncated. A complete set still needs application consistency checks across shards.

------------------------------------------------------------------------

# Part 18 --- Backup Status

## 24. Success Is Necessary, Not Sufficient

Monitor:

``` text
backup started
backup completed
backup failed
backup duration
backup size
last successful backup age
```

------------------------------------------------------------------------

# Part 19 --- Backup Age

## 25. Critical Metric

Track last job completion, latest usable capture time and age of the latest verified off-site recovery point separately. Alert when no verified point exists, its age approaches the RPO or the current job is too late to finish in budget. A newly copied old backup retains its original data age.

------------------------------------------------------------------------

# Part 20 --- Backup Duration

## 26. Trend

Increasing duration can indicate:

``` text
dataset growth
storage slowdown
network slowdown
resource contention
```

Track the trend.

------------------------------------------------------------------------

# Part 21 --- Backup Size

## 27. Trend

Unexpected changes may indicate:

``` text
data growth
retention changes
compression changes
missing data
backup malfunction
```

------------------------------------------------------------------------

# Part 22 --- Recovery Point Selection

## 28. Do Not Automatically Choose Newest

Suppose corruption begins at 10:00 and is detected at 13:00. Backups captured at 11:00 and 12:00 may contain the error. Select the newest verified set entirely before the unsafe interval. If the error could have started at 09:40, move the cutoff to 09:40. Treat a capture spanning the boundary as suspect. Preserve later copies for investigation and reconciliation.

------------------------------------------------------------------------

# Part 23 --- Recovery Timeline

## 29. Build Before Restore

Record:

``` text
last known good time
first known bad time
deployment changes
operator actions
application errors
backup timestamps
```

Then choose the restore point.

------------------------------------------------------------------------

# Part 24 --- Restore Isolation

## 30. Safer Pattern

Provision a fresh database with a distinct ID and isolated endpoint. Block production clients, consumers, webhooks and outbound jobs. Verify target identity, emptiness, version compatibility, storage access and capacity independently before import. Use an identity scoped to the recovery environment. A failed import leaves the target untrusted. Preserve the logs, diagnose the cause and use a fresh isolated target for another attempt.

------------------------------------------------------------------------

# Part 25 --- Restore Validation

## 31. Technical Validation

Check:

``` text
Redis starts
database is accessible
key counts are plausible
expected data types exist
memory is plausible
critical keys exist
```

------------------------------------------------------------------------

## 32. Application Validation

Also check:

``` text
application can connect
critical reads work
critical writes work where appropriate
business records are correct
event/session state is acceptable
```

------------------------------------------------------------------------

# Part 26 --- Data Validation

## 33. Golden Checks

Define known validation queries before an incident.

Examples:

``` text
known configuration key
known reference object
expected stream/group
expected cardinality range
business sample IDs
```

Do not invent validation during the outage.

------------------------------------------------------------------------

# Part 27 --- Key Count Caution

## 34. Not Enough

Matching total key count does not prove data correctness.

Two datasets can contain the same number of keys but different business
state.

------------------------------------------------------------------------

# Part 28 --- Logical Deletion Recovery

## 35. Scenario

At 14:00 an application mistakenly deletes a customer record. The deletion persists and propagates to replicas. At 15:00 the owner confirms the mistake. Recover the last valid state before 14:00 and check whether any subsequent legitimate deletion, correction or retention rule supersedes it.

------------------------------------------------------------------------

# Part 29 --- Selective Recovery

## 36. Prefer Minimal Scope When Safe

Restore into isolation and compare the historical value, type, expiry and dependent records with current authoritative state. Obtain approval for the exact correction. Use an application-level conditional write that rejects concurrent changes. An absent key alone cannot prove that restoring it is appropriate. Preserve the pre-change state and verify related indexes, downstream effects and application reads. Escalate if the operation spans records that must change together.

------------------------------------------------------------------------

# Part 30 --- Whole-Database Restore

## 37. Use When Necessary

Whole-database restore may be required after:

``` text
widespread corruption
database loss
large-scale deletion
major infrastructure loss
```

It has a larger blast radius than selective recovery.

------------------------------------------------------------------------

# Part 31 --- Restore Over Current State

## 38. Risk

Restoring an old backup can remove all valid changes made after the
backup.

Before restore, quantify:

``` text
what will be recovered
what will be lost
what can be replayed
```

------------------------------------------------------------------------

# Part 32 --- Change Freeze

## 39. Recovery Window

During some restore procedures, new application writes may need to be
stopped or redirected.

Otherwise the recovery target can move while restoration is underway.

------------------------------------------------------------------------

# Part 33 --- Recovery Delta

## 40. Post-Backup Changes

Identify the last included event or checkpoint for each partition. Replay only validated changes beyond that boundary, in order, with duplicate protection. Exclude the corrupting event and review dependent events. Stop on gaps, ambiguous ordering or unknown downstream effects. Compare the reconstructed result with an independent ledger before reopening writes. A scheduled RDB set alone does not provide arbitrary point-in-time replay.

------------------------------------------------------------------------

# Part 34 --- Streams and Queues

## 41. Special Care

Restoring older Redis Streams/queue state can reintroduce
already-processed work or remove newer work.

Validate:

``` text
event IDs
consumer groups
pending entries
idempotency
downstream state
```

------------------------------------------------------------------------

# Part 35 --- Sessions

## 42. Business Decision

Restoring old session data can create security or correctness concerns.

In some incidents it may be safer to invalidate sessions and require
reauthentication.

Coordinate with security/application owners.

------------------------------------------------------------------------

# Part 36 --- TTL and Restore

## 43. Expiring Data

Redis records expiry as an absolute timestamp. Time passes while a backup is in storage. A key written at 09:00 with one hour of life can already be absent after a 10:15 restore. Do not grant it a fresh hour. Verify source and target clock agreement and test the actual import path.

For modern Redis, PTTL returns milliseconds remaining, −1 for a persistent key and −2 for an absent key. Compare against the independently recorded expiry deadline. A missing key before its deadline needs investigation. Confirm that expired sessions cannot authorize access.

------------------------------------------------------------------------

# Part 37 --- Version Compatibility

## 44. Restore Target

Validate compatibility between:

``` text
backup format
source Redis version
target Redis version
Redis Enterprise version
modules
configuration
```

Do not assume any backup can be restored into any newer/older
environment.

------------------------------------------------------------------------

# Part 38 --- Module Compatibility

## 45. Data Types

If modules provide specialized data types, the recovery target must
support the required modules and compatible versions.

------------------------------------------------------------------------

# Part 39 --- Capacity Before Restore

## 46. Target Sizing

Measure resident memory after loading representative data, including data structures, modules, replication, buffers and operational headroom. Compressed RDB size cannot predict required RAM. Check storage, CPU, connections and bandwidth under recovery traffic. For Redis Software export, verify free local staging space on the hosting nodes and capacity at the destination. Export can fail at either stage.

------------------------------------------------------------------------

# Part 40 --- Restore Throughput

## 47. RTO Dependency

A 120 GiB backup over a path sustaining 200 MiB/s requires approximately 120 × 1,024 / 200 = 614.4 seconds for transfer alone. If the recovery objective is ten minutes, this path already exceeds it. Measure decryption, decompression, loading, validation and client recovery as well. Use observed aggregate throughput during parallel restores.

------------------------------------------------------------------------

# Part 41 --- Restore Scaling

## 48. Dataset Growth

If dataset doubles, restore time may change materially.

Re-test recovery as production data grows.

------------------------------------------------------------------------

# Part 42 --- Disaster Recovery

## 49. Scope

DR addresses failures beyond a single Redis node.

Examples:

``` text
entire cluster unavailable
availability-zone failure
region failure
cloud account/project failure
major security incident
```

------------------------------------------------------------------------

# Part 43 --- DR Architecture

## 50. Components

A DR design may require:

``` text
secondary infrastructure
backup copies
network connectivity
DNS/routing
secrets/certificates
Redis configuration
application configuration
monitoring
runbooks
```

Redis data alone is not enough.

------------------------------------------------------------------------

# Part 44 --- Warm vs. Cold Recovery

## 51. Cold DR

Infrastructure is created during disaster recovery.

Advantages:

``` text
lower steady-state cost
```

Costs:

``` text
longer RTO
more steps during incident
```

------------------------------------------------------------------------

## 52. Warm DR

Some infrastructure is pre-provisioned.

Advantages:

``` text
faster recovery
```

Costs:

``` text
higher steady-state cost
configuration-drift risk
```

------------------------------------------------------------------------

# Part 45 --- Cross-Region Backup

## 53. Region Loss

If DR must survive loss of the primary region, at least one required
recovery copy must remain accessible outside that failure domain.

------------------------------------------------------------------------

# Part 46 --- Network Dependencies

## 54. DR Connectivity

Validate:

``` text
VPC/VNet routing
firewall
private endpoints
DNS
TLS certificates
secrets
IAM
```

A perfect backup is useless if the recovery application cannot connect.

------------------------------------------------------------------------

# Part 47 --- Secret Recovery

## 55. Credentials

DR plans must include safe availability of:

``` text
Redis credentials
TLS material
cloud credentials
backup-storage permissions
application secrets
```

Do not store plaintext secrets in the runbook.

------------------------------------------------------------------------

# Part 48 --- DNS & Endpoint Cutover

## 56. Application Routing

Recovery may require changing:

``` text
DNS
service endpoint
application configuration
secret/config map
load balancer
```

Validate propagation and client reconnection behavior.

------------------------------------------------------------------------

# Part 49 --- Application Dependencies

## 57. Recovery Order

Redis may depend on or support:

``` text
databases
APIs
identity
message systems
configuration services
```

Define recovery order.

------------------------------------------------------------------------

# Part 50 --- DR Cutover

## 58. Sequence

For a single-writer DR design, the incident commander authorizes activation. Fence the old site from writes, including background clients and existing connections. If exclusive authority cannot be established, keep the recovery target isolated and escalate.

Restore and reconcile the target. Confirm security controls, capacity, persistence, replicas and backup configuration. Require technical and business approval before changing routing. Send a limited traffic sample, observe errors and latency, then expand only while the acceptance criteria hold. Keep a timestamped record of the first write accepted on the new side.

------------------------------------------------------------------------

# Part 51 --- DR Failback

## 59. Often Forgotten

Before the recovered site accepts writes, reversing routing may be safe if the old site is healthy and authoritative. After any writes, a routing reversal alone risks losing or diverging data. Keep one writer, preserve both histories and synchronize the original site from the current authority. Quiesce writes for final reconciliation, validate the result and obtain cutover approval. Verify client routing and backup protection after failback.

------------------------------------------------------------------------

# Part 52 --- Recovery Ownership

## 60. Roles

Define:

``` text
incident commander
Redis operator
cloud/platform operator
application owner
security owner
business validator
communications owner
```

Avoid unclear authority during a disaster.

------------------------------------------------------------------------

# Part 53 --- Recovery Decision

## 61. Declare Criteria

Document when to:

``` text
wait for local HA
restore locally
activate DR
perform selective recovery
perform whole-database recovery
```

------------------------------------------------------------------------

# Part 54 --- Recovery Runbook Inputs

## 62. Required

Runbook should identify:

``` text
database
backup location
backup inventory
credentials process
target environment
restore procedure
validation queries
routing procedure
rollback
contacts
```

------------------------------------------------------------------------

# Part 55 --- Observability

## 63. Backup Dashboard

Track:

``` text
last successful backup
backup age
duration
size
failure count
storage utilization
```

------------------------------------------------------------------------

## 64. Restore Dashboard

During tests/incidents track:

``` text
restore start
bytes transferred
restore progress
restore errors
target CPU/memory
validation status
```

------------------------------------------------------------------------

## 65. DR Dashboard

Track:

``` text
DR readiness
last DR test
RPO achieved
RTO achieved
configuration drift
backup replication health
```

------------------------------------------------------------------------

# Part 56 --- Alerting

## 66. Critical Alerts

Examples:

``` text
backup failed
last successful backup too old
backup storage near capacity
backup copy unavailable
restore validation failed
cross-region copy failed
```

------------------------------------------------------------------------

# Part 57 --- Backup Capacity

## 67. Inputs

Record:

``` text
backup size
frequency
retention
compression
growth
cross-region copies
temporary restore space
```

------------------------------------------------------------------------

# Part 58 --- Simple Capacity Estimate

## 68. Approximation

If one complete backup averages 20 GiB, 30 distinct retained backups require 600 GiB. A second full regional copy brings the total to 1,200 GiB before growth, staging, metadata and version retention. Count unique retained objects across tiers and include the space held by deletion protection. Size temporary restore space separately.

------------------------------------------------------------------------

# Part 59 --- Cost

## 69. Include Restore Costs

Backup economics include:

``` text
storage
API/operation cost
cross-region transfer
restore transfer
DR infrastructure
test environments
```

Do not optimize backup cost without considering recovery objectives.

------------------------------------------------------------------------

# Part 60 --- Hands-On Lab

## 70. Safety

Use a fresh, exclusive standard Redis Software source and a distinct, empty recovery database. Record both cluster/database IDs and TLS endpoints. Use a verified authenticated console, synthetic data, restricted credentials and an approved nonproduction destination. Do not use production connectivity, external consumers or Active-Active targets. Stop on unexpected replies, identity mismatch, uncertain permissions, inadequate space or missing evidence.

------------------------------------------------------------------------

# Part 61 --- Lab Dataset

## 71. Create

On the empty **source lab** only, run each command once. Require OK for every write. A nil reply indicates a collision. Stop and investigate instead of overwriting existing values.

```redis
SET tutorial:chapter36:customer:1001 '{"name":"Alice","tier":"gold"}' NX
SET tutorial:chapter36:customer:1002 '{"name":"Bob","tier":"silver"}' NX
SET tutorial:chapter36:config:version 7 NX
SET tutorial:chapter36:counter 1 NX
SET tutorial:chapter36:session:abc active EX 3600 NX
```

------------------------------------------------------------------------

# Part 62 --- Record Baseline

## 72. Validation

Record exact values and expiry outside the source. Use individual reads so different hash slots are safe.

```redis
GET tutorial:chapter36:customer:1001
GET tutorial:chapter36:customer:1002
GET tutorial:chapter36:config:version
GET tutorial:chapter36:counter
GET tutorial:chapter36:session:abc
PTTL tutorial:chapter36:session:abc
```

Expect both original JSON strings, 7, 1 and active. Confirm the four persistent keys each return −1 from PTTL. Require a positive session lifetime close to 3,600,000 ms. On a synchronized observer, record Unix milliseconds immediately before and after the PTTL request. Estimate the original expiry as the midpoint plus the returned milliseconds. Retain that integer for section 83. Verify the combined timing and clock uncertainty fits the two-second lab allowance. Otherwise defer the timing check.

------------------------------------------------------------------------

# Part 63 --- Create Backup

## 73. Product-Supported Procedure

Quiesce source writes. In Redis Software Cluster Manager choose the **source** under Databases, open Configuration, select the actions menu and choose Export. Verify the approved storage destination and unique run location, then export once.

Wait for completion and compare all resulting shard files with the section 23 inventory. Verify the recovery identity can read and decrypt the intended object versions. Record the capture bounds and completion separately. Keep the source unchanged until checks succeed. If a capture timestamp is unknown, retain that uncertainty.

------------------------------------------------------------------------

# Part 64 --- Modify Data After Backup

## 74. Changes

Reconfirm the exclusive source ID and baseline values. On this disposable source only, create two valid changes and one synthetic mistake.

```redis
SET tutorial:chapter36:config:version 8 XX
INCR tutorial:chapter36:counter
DEL tutorial:chapter36:customer:1001
```

Expect OK, 2 and 1 respectively. Record timestamps and read back version 8, counter 2 and the absent first customer. Stop on an uncertain outcome. Never retry the increment blindly.

------------------------------------------------------------------------

# Part 65 --- Restore to Isolated Target

## 75. Procedure

**Standard import erases existing target data.** Verify the recovery database has a different identity from the source, is empty, and has no application writers. Stop if any check fails.

In Cluster Manager select the **recovery target** under Databases, open Configuration, then actions → Import. Supply the verified file set from one export using the supported storage workflow. Confirm the target and every source object before starting. If the interface cannot represent the entire set, use the documented multi-source import workflow for that release or defer. Record completion status and any warnings. Keep traffic blocked.

------------------------------------------------------------------------

# Part 66 --- Validate Restore

## 76. Check

Repeat section 72 on the isolated target. Expect both customers, version 7 and counter 1. Check the session against its original expiry with section 83. Recheck that the separate source still holds version 8, counter 2 and the deletion. Validate the import run and shard inventory independently. Five example keys alone cannot establish complete database recovery.

------------------------------------------------------------------------

# Part 67 --- Selective Recovery Lab

## 77. Recover One Deleted Key

Verify that the restored first customer is the exact persistent string from section 71. Confirm the source key is still absent and no legitimate change supersedes the lab deletion. On the exclusive **source lab** only, run this conditional insertion once.

```redis
SET tutorial:chapter36:customer:1001 '{"name":"Alice","tier":"gold"}' NX
```

Require OK. On nil or timeout, stop and reconcile. Verify both customer values, version 8 and counter 2 on the source. This procedure applies only to the persistent synthetic string. It would discard expiry or type information for other kinds of records.

------------------------------------------------------------------------

# Part 68 --- Whole Restore Comparison

## 78. Analyze

Compare what would happen if the entire old backup replaced current
state:

``` text
customer:1001 restored
but
config version 8 -> 7
newer counter changes lost
other post-backup changes lost
```

Document the blast radius.

------------------------------------------------------------------------

# Part 69 --- Restore Timing

## 79. Measure

Record:

``` text
backup selection time
target preparation time
restore duration
validation duration
cutover simulation
elapsed time to stable service versus RTO
```

------------------------------------------------------------------------

# Part 70 --- Backup Age Test

## 80. Calculate

For a readiness check, subtract the latest verified usable capture time from the current time. For an incident, use the agreed reference event instead of the current clock. Record the age of the oldest required shard capture as a conservative measure of exposure. If a complete usable set cannot be established, report recovery coverage as unknown.

------------------------------------------------------------------------

# Part 71 --- Recovery-Point Selection Lab

## 81. Simulate Corruption

Use integer minutes from midnight UTC on one day. A bad change begins at 10:00 (600). Shard A was captured at 09:10 (550), shard B at 09:15 (555). The oldest required capture is 50 minutes behind the incident, exceeding a 45-minute target.

The offline worksheet assumes an independently verified inventory from **one database and one run**. Mark a file verified only after identity, integrity, availability and content checks. Use the strict cutoff for this corruption scenario. Reject uncertain intervals crossing it before entering the data.

```python
def evaluate(expected, files, incident, cutoff, target):
    # Times are integer minutes from one UTC origin.
    if any(type(n) is not int or n < 0 for n in (incident, cutoff, target)):
        raise ValueError("invalid time or objective")
    if not expected or cutoff > incident:
        raise ValueError("invalid inventory or cutoff")
    seen = set()
    captures = []
    for shard, capture, verified in files:
        if shard in seen or verified is not True:
            raise ValueError("duplicate or unverified file")
        if type(capture) is not int or not 0 <= capture < cutoff:
            raise ValueError("unknown or unsafe capture")
        seen.add(shard)
        captures.append(capture)
    if seen != expected:
        raise ValueError("shard inventory mismatch")
    age = incident - min(captures)
    return age, age <= target


print(evaluate({"A", "B"}, [("A", 550, True), ("B", 555, True)],
               incident=600, cutoff=600, target=45))
```

Expected output is `(50, False)`. Repeat with a missing shard, a duplicate and a capture at the cutoff. Each must raise an error. This calculation screens time exposure only. Independently reconcile cross-shard business invariants and later valid writes.

------------------------------------------------------------------------

# Part 72 --- DR Drill

## 82. Simulated Secondary Environment

Without affecting production:

1.  assume primary site unavailable;
2.  prepare secondary environment;
3.  retrieve backup;
4.  restore;
5.  validate;
6.  simulate endpoint cutover;
7.  run application smoke tests;
8.  record RPO/RTO;
9.  simulate failback plan.

------------------------------------------------------------------------

# Part 73 --- Validation Script

## 83. Python

Use the [Chapter 11 connection helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py` with its documented TLS and ACL settings. Confirm the recovery target independently. Permit PING, GET and PTTL with data access restricted to the synthetic prefix. Enter the original expiry estimate from section 72. Run against a quiescent restored target.

```python
from time import time_ns

PREFIX = "tutorial:chapter36:"
EXPECTED = {
    "customer:1001": b'{"name":"Alice","tier":"gold"}',
    "customer:1002": b'{"name":"Bob","tier":"silver"}',
    "config:version": b"7",
    "counter": b"1",
}


def now_ms():
    return time_ns() // 1_000_000


def validate(client, expiry_ms, clock=now_ms):
    if type(expiry_ms) is not int or expiry_ms <= 0:
        raise ValueError("invalid baseline expiry")
    for suffix, expected in EXPECTED.items():
        key = PREFIX + suffix
        if client.get(key) != expected or client.pttl(key) != -1:
            raise ValueError("persistent fixture mismatch: " + suffix)

    session = PREFIX + "session:abc"
    start = clock()
    value = client.get(session)
    ttl = client.pttl(session)
    end = clock()
    margin = 2000
    if end < start or end - start > margin or type(ttl) is not int:
        raise ValueError("invalid timing or reply")
    if start > expiry_ms + margin:
        if value is not None or ttl != -2:
            raise ValueError("expired session still present")
    elif end < expiry_ms - margin:
        if value != b"active" or not (
            expiry_ms - end - margin <= ttl <= expiry_ms - start + margin
        ):
            raise ValueError("unexpected session value or expiry")
    else:
        raise ValueError("expiry boundary uncertain, repeat after expiry")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    expiry = int(input("Source baseline expiry in Unix milliseconds: "))
    client = connect_approved("DISPOSABLE CH36 RESTORE TARGET")
    try:
        validate(client, expiry)
    finally:
        client.close()
    print("Five fixture checks passed")
```

The two-second allowance is illustrative. A failed read, wrong type, unexpected expiry or uncertain boundary blocks acceptance. Preserve the failure and investigate. If the request overlaps expiry, check again after the boundary. A late check can confirm absence but cannot prove that the session was restored before it expired. Run a separate pre-expiry test for that claim. The success message covers only these fixtures.

------------------------------------------------------------------------

# Part 74 --- Failure Injection

## 84. Failure 1 --- Backup Job Failure

Simulate a failed backup in the disposable workflow.

Verify alerting and backup-age monitoring.

------------------------------------------------------------------------

## 85. Failure 2 --- Stale Backup

Use section 81 with a simulated age above the target. Exercise the alert with a synthetic timestamp while the scheduler reports success. Keep real backup schedules enabled.

------------------------------------------------------------------------

## 86. Failure 3 --- Wrong Recovery Point

Restore a backup created after simulated corruption.

Verify validation catches the bad state.

------------------------------------------------------------------------

## 87. Failure 4 --- Missing Backup Permission

Use a dedicated test identity without access to the synthetic backup. Confirm the isolated preflight denies retrieval, record the redacted error and stop before import. Repeat with the approved lab recovery identity. Leave existing access policies intact.

------------------------------------------------------------------------

## 88. Failure 5 --- Insufficient Target Capacity

Use a deliberately undersized disposable target or capacity model.

Observe/prevent restore failure.

------------------------------------------------------------------------

## 89. Failure 6 --- Slow Backup Storage

Throttle or simulate slow lab storage.

Measure RTO impact.

------------------------------------------------------------------------

## 90. Failure 7 --- Logical Deletion

Delete a known lab key, then recover it selectively from an earlier
backup.

------------------------------------------------------------------------

## 91. Failure 8 --- Whole Restore Causes Regression

Demonstrate that restoring an old full backup would roll back valid
post-backup changes.

------------------------------------------------------------------------

## 92. Failure 9 --- DR Connectivity Failure

Simulate unavailable DNS/firewall/secret configuration in the secondary
environment.

Verify the data restore alone does not complete recovery.

------------------------------------------------------------------------

## 93. Failure 10 --- Restore Validation Failure

Intentionally make a golden validation check fail.

Verify cutover is blocked.

------------------------------------------------------------------------

# Part 75 --- Troubleshooting

## 94. Backup Failed

Check:

``` text
Redis/product logs
backup destination
credentials
network
storage capacity
permissions
resource pressure
```

------------------------------------------------------------------------

## 95. Backup Too Slow

Check:

``` text
dataset growth
network throughput
storage throughput
CPU
concurrent workload
backup destination health
```

------------------------------------------------------------------------

## 96. Backup Size Unexpectedly Large

Check:

``` text
dataset growth
large keys
retention/config changes
compression
duplicate copies
```

------------------------------------------------------------------------

## 97. Restore Cannot Start

Check:

``` text
backup exists
backup readable
permissions
target compatibility
target capacity
network
```

------------------------------------------------------------------------

## 98. Restore Completes but Data Is Wrong

Check:

``` text
selected recovery point
source database
backup timestamp
logical corruption timeline
version compatibility
validation procedure
```

Do not cut over until correctness is established.

------------------------------------------------------------------------

## 99. Restore Too Slow

Check:

``` text
backup size
source storage throughput
network
target storage
CPU
memory
load/startup phase
```

------------------------------------------------------------------------

## 100. DR Application Cannot Connect

Check:

``` text
DNS
routing
firewall
TLS
credentials
endpoint
application configuration
```

------------------------------------------------------------------------

## 101. DR RTO Missed

Break down the timeline:

``` text
decision
infrastructure
backup retrieval
restore
validation
routing
application startup
```

Optimize the actual bottleneck.

------------------------------------------------------------------------

# Part 76 --- Production Runbooks

## 102. Runbook --- Backup Failure

1. Identify the failed database, run and affected shards.
2. Find the last complete usable set for each required failure domain.
3. Measure exposure from capture time and escalate any projected RPO breach.
4. Check local staging, destination capacity, connectivity, credentials and key access.
5. Correct the failure and run one approved replacement backup.
6. Verify all artifacts, remote availability and recovery access. Document the gap and schedule a validation restore.

------------------------------------------------------------------------

## 103. Runbook --- Accidental Key Deletion

1. Confirm the deletion time, ownership and authority to recover the record.
2. Preserve evidence and prevent conflicting changes.
3. Restore a verified pre-deletion set to an isolated target.
4. Validate the historical type, value, dependencies, expiry and later changes.
5. Apply the approved conditional correction only if current state still permits it.
6. Verify application behavior and related data. Record the result and prevention actions.

------------------------------------------------------------------------

## 104. Runbook --- Whole Database Recovery

1. Assign a recovery owner, preserve current state and fence affected writes.
2. Establish the safe cutoff, inventory and possible loss. Obtain owner approval.
3. Verify a fresh isolated target and import the complete validated set.
4. Reconcile valid later changes and verify technical and business checks.
5. Apply section 58 cutover controls. Stop if authority or validation is unclear.
6. Monitor stability, record elapsed time and protect the post-cutover history.

------------------------------------------------------------------------

## 105. Runbook --- Regional/Site DR

1. Declare DR, assign roles and establish exclusive write authority.
2. Confirm recovery-region access to data, keys, identity, network and configuration.
3. Restore the verified off-site set into isolation and reconcile subsequent changes.
4. Test application dependencies, business flows and protection in the recovery region.
5. Obtain approval and follow section 58 for staged routing and monitoring.
6. Record exposure, application recovery and unresolved gaps. Use section 59 for any reversal.

------------------------------------------------------------------------

## 106. Runbook --- DR Failback

1. Confirm the original site is healthy and identify the current authoritative writer.
2. Rebuild the isolated original environment using the authoritative data.
3. Freeze writes for the final delta and verify consistency before routing changes.
4. Confirm the previous writer is fenced. Obtain approval and shift traffic in stages.
5. Validate business operations, monitor convergence and re-establish backup and DR coverage.
6. If checks fail, preserve both histories and follow section 59 before reversing traffic.

------------------------------------------------------------------------

# Part 77 --- Backup Design Template

## 107. Fields

``` text
Database:
Owner:
Data classification:
Authoritative source:
Backup required:
Backup method:
Backup frequency:
Expected RPO:
Retention:
Backup location:
Cross-region copy:
Encryption:
Backup identity:
Restore identity:
Delete protection:
Average backup size:
Backup growth:
Last verified complete capture and off-site availability:
Last restore test:
Observed restore duration:
Expected RTO:
Validation queries:
Runbook:
```

------------------------------------------------------------------------

# Part 78 --- DR Design Template

## 108. Fields

``` text
Primary region/site:
Secondary region/site:
DR model:
Cold/warm/hot:
Backup availability:
Infrastructure readiness:
Redis version:
Modules:
Network:
DNS:
TLS:
Secret references only:
Application configuration:
Recovery order:
Expected RPO:
Expected RTO:
Cutover:
Rollback:
Failback:
Last DR drill:
Observed RPO:
Observed RTO:
Owners:
```

------------------------------------------------------------------------

# Part 79 --- Recovery Test Record

## 109. Evidence

Record the drill date, mode (live or simulated), owner, source and target IDs, backup run, shard files, capture bounds, integrity results and off-site availability. Include the failure reference time, selection rationale, import timeline, validation results, unresolved writes, first successful transaction, stable service time, cutover and failback decisions, RPO/RTO comparisons and remediation owners. Redact customer data, credentials and signed URLs.

------------------------------------------------------------------------

# Part 80 --- RPO Validation

## 110. Formula

Backup-only exposure is the interval from the selected verified recovery point to the agreed failure event. For multiple shards use section 81 and verify consistency separately. When replay advances recovery, record the last continuous verified business checkpoint after replay. Missing evidence or unexplained gaps prevent a pass. For delayed corruption, report the detection delay and any valid intervening work still requiring reconciliation.

------------------------------------------------------------------------

# Part 81 --- RTO Validation

## 111. Measure

Do not stop the clock at:

``` text
restore complete
```

Stop when:

``` text
application is stably serving validated business traffic
```

------------------------------------------------------------------------

# Part 82 --- Recovery Drill Frequency

## 112. Risk-Based

Drill frequency depends on:

``` text
business criticality
data change rate
architecture change
compliance
previous failures
```

Repeat after significant topology or backup-system changes.

------------------------------------------------------------------------

# Part 83 --- Production Acceptance Checklist

## 113. Backup, Restore & DR

-   [ ] Redis data classification documented.
-   [ ] Authoritative source documented.
-   [ ] Backup requirement documented.
-   [ ] RPO defined.
-   [ ] RTO defined.
-   [ ] Backup frequency supports RPO.
-   [ ] Retention supports delayed-corruption recovery.
-   [ ] Backup location documented.
-   [ ] Failure-domain independence reviewed.
-   [ ] Cross-region copy implemented where required.
-   [ ] Encryption validated.
-   [ ] Backup access controls reviewed.
-   [ ] Backup deletion permissions restricted.
-   [ ] Last-successful-backup age monitored.
-   [ ] Backup duration monitored.
-   [ ] Backup size monitored.
-   [ ] Backup storage capacity monitored.
-   [ ] Recovery-point selection procedure documented.
-   [ ] Isolated restore tested.
-   [ ] Technical validation automated where possible.
-   [ ] Business validation defined.
-   [ ] Selective recovery tested.
-   [ ] Whole-database restore tested.
-   [ ] Restore performance measured.
-   [ ] Version/module compatibility validated.
-   [ ] DR environment documented.
-   [ ] DR network/secrets tested.
-   [ ] DR cutover tested.
-   [ ] Failback procedure documented.
-   [ ] DR drill completed.
-   [ ] Achieved RPO/RTO recorded.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 114. Questions

1.  Why is persistence not a backup?
2.  Why is replication not a backup?
3.  What failures does backup protect against?
4.  What is backup RPO?
5.  What is restore RTO?
6.  Why should RTO include validation and cutover?
7.  Why does backup frequency depend on RPO?
8.  Why are multiple historical restore points useful?
9.  Why should backup storage be failure-domain independent?
10. Why should backup deletion permissions be restricted?
11. Why monitor last-successful-backup age?
12. Why is backup duration a useful trend?
13. Why should you not automatically restore the newest backup?
14. What is a last-known-good time?
15. Why restore into an isolated target first?
16. Why is key count alone insufficient validation?
17. When is selective recovery safer than full restore?
18. What valid data can a whole-database restore remove?
19. Why do Streams require special restore planning?
20. Why can old session restoration be risky?
21. Why must target version/module compatibility be validated?
22. What determines restore throughput?
23. What is cold DR?
24. What is warm DR?
25. Why does regional DR need an off-region recovery copy?
26. Why are DNS, secrets, and firewall part of DR?
27. Why must failback be designed?
28. Why should recovery drills be repeated?
29. When is a backup considered proven?
30. What must pass before Redis DR is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 115. Lab Completion

Record live, simulated, failed, deferred or inapplicable for each exercise. Keep unexecuted live checks open.

-   [ ] Created Chapter 36 test dataset.
-   [ ] Recorded baseline values.
-   [ ] Created a supported backup.
-   [ ] Recorded backup metadata.
-   [ ] Modified data after backup.
-   [ ] Deleted known lab data.
-   [ ] Restored backup to isolated target.
-   [ ] Validated restored values.
-   [ ] Performed selective recovery.
-   [ ] Compared selective vs. full restore.
-   [ ] Measured restore timing.
-   [ ] Calculated backup age.
-   [ ] Practiced recovery-point selection.
-   [ ] Executed simulated DR drill.
-   [ ] Ran automated golden validation.
-   [ ] Tested backup failure.
-   [ ] Tested stale backup.
-   [ ] Tested wrong recovery point.
-   [ ] Tested permission failure.
-   [ ] Tested insufficient target capacity.
-   [ ] Tested slow restore.
-   [ ] Tested logical deletion recovery.
-   [ ] Tested full-restore regression risk.
-   [ ] Tested DR connectivity failure.
-   [ ] Tested validation failure.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed backup design template.
-   [ ] Completed DR design template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 116. Lab Cleanup

Stop test clients, remove simulated faults and retain sanitized evidence. Verify ownership and retention rules against the resource inventory before retiring the exclusive lab databases and temporary identities. Let the approved lifecycle policy handle backup artifacts, including immutable copies. Do not delete shared objects or production backups. Confirm normal schedules and monitoring remain healthy.

------------------------------------------------------------------------

# 117. Key Takeaways

1.  Persistence, replication, backup, and DR solve different failure
    problems.
2.  A backup is not proven until it has been restored successfully.
3.  Backup frequency must support the required RPO.
4.  Retention must account for delayed detection of corruption.
5.  Backup copies should survive the failure domains in the DR threat
    model.
6.  Backup data requires encryption and strict access control.
7.  Backup deletion permission is a high-impact security capability.
8.  Monitor last-successful-backup age, not only scheduled-job status.
9.  Backup duration and size trends reveal operational changes.
10. The newest backup is not always the correct recovery point.
11. Build an incident timeline before choosing a restore point.
12. Restore into an isolated environment before destructive cutover
    where possible.
13. Technical restore success does not prove business correctness.
14. Golden validation checks should exist before an incident.
15. Selective recovery can avoid rolling back unrelated valid changes.
16. Whole-database restore has a large blast radius.
17. Streams, queues, sessions, TTLs, and module data need
    workload-specific restore validation.
18. Restore target capacity and compatibility must be proven.
19. Restore throughput directly affects RTO.
20. DR requires infrastructure, network, DNS, secrets, applications, and
    data---not Redis data alone.
21. Cross-region DR requires recovery data outside the failed region
    where regional loss is in scope.
22. Failback must be designed and tested, not improvised.
23. Recovery ownership and decision authority must be explicit.
24. DR drills should record achieved RPO and application-visible RTO.
25. Production data protection is complete only when backup, restore,
    validation, cutover, and failback are all operationally proven.

------------------------------------------------------------------------

# 118. References

Match these official Redis references to the deployed release. Check the storage provider's documentation separately for authorization, key availability and retention controls.

- [Redis Software scheduled backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Redis Software on-demand export and temporary storage](https://redis.io/docs/latest/operate/rs/databases/import-export/export-data/)
- [Redis Software import and Active-Active behavior](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Expiration and clock behavior](https://redis.io/docs/latest/commands/expire/)
- [PTTL return values](https://redis.io/docs/latest/commands/pttl/)
- [SET conditions and expiry](https://redis.io/docs/latest/commands/set/)
- [GET replies](https://redis.io/docs/latest/commands/get/)
- [Redis Open Source persistence and backups](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 37 — Redis Enterprise Active-Active, Geo-Distribution & Multi-Region Engineering](37-redis-enterprise-active-active-geo-distribution-multi-region-engineering.md)

Chapter 37 will cover:

-   multi-region architecture
-   local vs. global availability
-   Active-Active concepts
-   CRDT-based conflict handling
-   replication between regions
-   network latency
-   partition behavior
-   data-type semantics
-   conflict resolution
-   region loss
-   application routing
-   topology design
-   capacity
-   observability
-   failure injection
-   regional recovery
-   troubleshooting
-   production runbooks
-   acceptance validation
