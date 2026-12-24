# Chapter 08 — Replication Architecture & Primary/Replica Behavior

[← Previous · 07](07-hash-slots-key-distribution-sharding-internals.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 09 →](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production High Availability\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers,
Developers\
**Lab type:** Replication topology inspection, lag analysis,
failure-domain review, failover tabletop, degraded-HA troubleshooting,
recovery validation, and production acceptance\
**Review scope (2026-12-22):** Self-managed Redis Software standard (non-Active-Active) database replication and supported HA. Product release, database engine, Kubernetes, Flash/Auto Tiering, and cross-cluster modes may have additional constraints. Core lab is offline or approved read-only inspection; all failure scenarios are tabletop. No live Redis Software cluster was used.

------------------------------------------------------------------------

## 1. Objective

Replication is one of the foundations of Redis Enterprise high
availability.

A replicated database maintains redundant shard copies so that a failure
of a primary shard, node, or supported failure domain does not
automatically mean loss of database availability.

Conceptually:

``` text
Application
    |
    v
Database Endpoint
    |
    v
Primary Shard
    |
    v
Replica Shard
```

But production replication requires more understanding than:

``` text
replication = enabled
```

An SRE must know:

``` text
where the primary is
where the replica is
whether replication is healthy
whether the copies are in separate failure domains
whether the replica is current enough
what happens during failover
what happens after failover
how redundancy is restored
what data-loss window the architecture permits
```

By the end, you should be able to:

-   Explain primary/replica architecture.
-   Explain asynchronous replication concepts.
-   Explain replication lag.
-   Understand synchronization and resynchronization.
-   Understand failover at an operational level.
-   Explain why availability and durability are different.
-   Explain why replication is not backup.
-   Identify potential acknowledged-write loss scenarios.
-   Understand replica placement requirements.
-   Detect degraded redundancy.
-   Build a replication topology map.
-   Analyze node and shard failure scenarios.
-   Validate HA after recovery.
-   Build replication and failover runbooks.

------------------------------------------------------------------------

# Part 1 --- Why Replication Exists

## 2. Without Replication

A single primary shard:

``` text
Primary Shard
```

has no redundant shard copy.

If that shard becomes unavailable, availability and recovery depend on
the broader database architecture and recovery mechanisms.

For production services requiring high availability, this is usually
insufficient.

A non-replicated database can still use persistence or external backups for restart/restore, but those are recovery mechanisms rather than a ready redundant copy. For reconstructible caches with accepted outage and data-loss risk, document the exception with the workload owner.

------------------------------------------------------------------------

## 3. With Replication

A replicated shard has:

``` text
Primary
   |
   v
Replica
```

For a multi-shard database:

``` text
Database
|
+-- P1 -> R1
+-- P2 -> R2
+-- P3 -> R3
+-- P4 -> R4
```

Each primary partition has a redundant copy.

In an ordinary replicated Redis Software database there is one replica shard for each primary shard, managed by the platform; four primary partitions with replication require eight shard processes. Replication does not increase the number of primary hash partitions. This differs from unmanaged Redis OSS replication topologies, where multiple replicas can be configured. The data endpoint and cluster management plane are separate; see [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md).

------------------------------------------------------------------------

# Part 2 --- Primary Behavior

## 4. Primary Shard

The primary is the active shard copy for its portion of the database.

Client operations routed to that partition are handled through the
active database architecture.

Writes change the primary's state and must then be propagated according
to the replication design.

Standard proxy mode routes operations to the responsible primary; the primary role owns the assigned slot range. Internal shard addresses are platform-managed and must not be configured as normal application endpoints. With OSS Cluster API use a supported cluster-aware client and the advertised proxy endpoints, not direct shard processes.

------------------------------------------------------------------------

## 5. Primary Is Not a Permanent Machine Identity

Do not think:

``` text
Node 1 is always primary
```

Think:

``` text
a shard currently has an active primary copy on Node 1
```

During failover or maintenance, roles and placement can change.

Runbooks should reference:

``` text
database
shard
role
node
```

rather than assuming static placement forever.

Capture the role and slot ownership at a defined timestamp. After a promotion, a shard UID may retain its identity while its role changes, and a replacement replica may have a new UID; do not assume pairing by numerical IDs or fixed hostnames.

------------------------------------------------------------------------

# Part 3 --- Replica Behavior

## 6. Replica Shard

A replica maintains a copy of a primary shard's data.

Conceptually:

``` text
Primary changes
      |
      v
Replication stream
      |
      v
Replica applies changes
```

The replica supports high availability.

The ordinary replica is a redundant copy for HA, not a second writable primary or an automatically exposed read-scaling service. Cross-cluster Replica Of (active-passive), Active-Active CRDT synchronization and local primary/replica HA are distinct mechanisms with different guarantees and metrics. Local replication does not by itself provide region-level DR.

------------------------------------------------------------------------

## 7. Replica Is Not Backup

Suppose an application executes:

``` text
DEL synthetic:customer:1001
```

This is illustrative pseudocode; do not execute against customer keys. If the deletion is replicated:

``` text
Primary -> delete
Replica -> delete
```

The replica does not preserve the previous logical value simply because
it is a replica.

Therefore:

``` text
replication != backup
```

Backup and recovery are covered later.

Keep independently protected backups in an approved storage/failure domain, enforce retention and access controls, and test restores to a separate database. Expiration, evictions and erroneous writes can also propagate. A backup's age, completeness and restorability determine its recovery value.

------------------------------------------------------------------------

# Part 4 --- Replication Timing

## 8. Replication Is Not Magic Synchrony

Ordinary primary-to-replica replication is asynchronous by default. The proxy can return the primary's successful write reply before the replica has processed that change. Replication progress acknowledgments happen independently of normal client command replies.

``` text
App -- write --> proxy --> primary
App <-- reply -- proxy <-- primary
                           |
                           +--> replication stream --> replica
                           <-- replication progress acknowledgment
```

The paths overlap in time; the diagram does not imply replica processing always follows the client reply. With an explicitly supported acknowledgment command such as WAIT, the client may request stronger evidence for prior writes, at the cost of latency/availability (Section 14). Do not equate either an ordinary write reply or replica link-up status with durable persistence.

------------------------------------------------------------------------

## 9. Replication Lag

Replication lag means a replica is behind its primary in a measurable way. A sample can describe stream-offset difference (bytes), last observed communication (seconds), synchronization progress or another documented metric. Do not treat bytes as seconds or assume that zero offset difference proves application correctness.

If both offsets refer to the same replication history and pair and are sampled at a comparable time, a conceptual byte gap is:

``` text
primary stream offset - replica acknowledged offset
```

For example 12,000,000 minus 10,000,000 = 2,000,000 bytes. If the stream has recently advanced at 500,000 bytes/s, the gap corresponds to roughly four seconds of that *recent generated stream volume*, not a measured four-second data-loss window or a catch-up guarantee. Offset resets, role changes, different replication histories, stale/missing samples or negative differences invalidate the comparison. To estimate catch-up, measure replica apply capacity relative to ongoing generation as well.

Redis Software metrics vary by exporter and release. Use the documented per-shard monitoring and replication state (Section 29). Do not use Replica Of or Active-Active cross-instance lag as a local HA replica metric.

------------------------------------------------------------------------

## 10. Why Lag Matters

Suppose:

``` text
Primary accepts write W1
Primary fails
Replica has not yet received/applied W1
```

If failover promotes the replica before W1 exists there, the
acknowledged state can differ from what the application expected.

This is why:

``` text
high availability
```

does not automatically mean:

``` text
zero data loss under every failure
```

A successful SET/INCR response in the default asynchronous flow establishes primary execution, not guaranteed survival of that write across every failover. A replica may have applied a write before failure without the client receiving the response. Distinguish an observed missing acknowledged operation from a request with unknown outcome.

------------------------------------------------------------------------

# Part 5 --- Availability vs Durability

## 11. Availability

Availability asks:

> Can the application continue using Redis?

Replication primarily supports this goal.

Define the measured service boundary: endpoint reachability, authenticated protocol, successful application transactions, error rate and latency SLO. A healthy Redis process or reachable replica alone does not prove application availability.

------------------------------------------------------------------------

## 12. Durability

Durability asks:

> What data survives a failure?

This depends on architecture including:

``` text
replication
persistence
failure timing
backup
application semantics
```

A database can be highly available while still having a non-zero failure
window for the most recent writes.

Durability targets are workload-specific: a reconstructible cache may tolerate rebuild from its source, while workflow state, sessions or counters may need stronger application reconciliation or an authoritative durable datastore. Treat RPO separately for single-node failure, zone loss, whole-region loss and logical corruption.

------------------------------------------------------------------------

# Part 6 --- Acknowledged Writes

## 13. Ambiguous Failure Window

Consider three common outcomes in an ordinary asynchronous deployment:

| Observed by client | Possible primary and replica state | Required application action |
| --- | --- | --- |
| Write returned success, replica had not applied it before primary failure | Promoted state might lack the write | Reconcile against durable source and measured RPO. |
| Connection timed out after the primary applied the write | Write may or may not survive; client cannot know from timeout | Resolve via idempotency key or read/reconcile workflow. |
| Write returned success and the required replica acknowledgment was confirmed | Better evidence of replication, not immunity to correlated failure or persistence loss | Evaluate remaining failure cases against documented architecture. |

A timeout is not a rollback. Blindly retrying non-idempotent commands such as INCR, list pushes or payment/workflow state transitions can duplicate an effect. Even repeating SET can overwrite a concurrent update or reset TTL. Use a business-operation ID, versioning/conditional update or authoritative durable record as appropriate. Design and test the reconciliation contract; adding a retry alone is not correctness.

------------------------------------------------------------------------

## 14. Do Not Invent Stronger Guarantees

**Acknowledgment controls, not unconditional zero-data-loss guarantees.**

For an approved standard, single-primary replicated test database, the following is a conceptual *same-connection* interaction (not a default live lab):

``` text
SET tutorial:chapter08:<unique-test-key> example NX EX 300
OK
WAIT 1 500
(integer) 1
```

- WAIT waits for preceding writes issued on the **same connection** to reach the requested number of replicas, or for the timeout. A normal Redis Software replicated shard has one HA replica, so 1 is the relevant target. Check that SET returned OK, not a null NX result.
- A result of 1 confirms the required replica acknowledgment for the prior connection's writes; 0 means the target was not confirmed by the deadline, not that the write was undone. A connection lost during WAIT is also ambiguous.
- Use a positive bounded timeout in milliseconds; 0 waits indefinitely. Account for WAIT and connect/socket/overall request deadlines. Do not implement SET in one redis-cli invocation and WAIT in another. Application clients must pin the same connection and, for sharded or OSS Cluster API deployments, verify product-supported routing/acknowledgment coverage for the affected shards. This example is scoped to a single primary.
- WAITAOF (introduced in Redis OSS 7.2; verify installed Redis Software/engine support, AOF/persistence mode and restrictions) accepts a local fsync count (0 or 1), a replica fsync count and a timeout. For an approved replicated database using the documented AOF every-write strategy, `WAITAOF 0 1 500` requests one replica fsync acknowledgment, not a local fsync. Inspect both returned counts; a shortfall is not rollback. Do not request a local fsync blindly when persistence is handled by the replica. Verify compatibility in the actual configuration.
- Neither command establishes consensus/strong consistency nor prevents all data loss. During failover, maintenance or replica recreation, the required acknowledgment may be unavailable. Choose the response to that condition together with the application and business owner; count it against the application's write SLO.

WAIT for local primary/replica replication is not an acknowledgment of Active-Active replication to another cluster. See [Redis Software consistency during replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/consistency/), [WAIT](https://redis.io/docs/latest/commands/wait/), [WAITAOF](https://redis.io/docs/latest/commands/waitaof/) and the [WAIT considerations FAQ](https://redis.io/faq/doc/1od27s187h/considerations-about-the-wait-command-in-redis-enterprise).

------------------------------------------------------------------------

# Part 7 --- Replica Placement

## 15. Same-Node Placement Risk

Conceptually unsafe for node-level HA:

``` text
Node 1
|
+-- P1
+-- R1
```

Node 1 failure removes both copies.

This diagram is an anti-pattern illustrating why collocation is unsafe, not the normal supported placement of Redis Software replication: the platform ordinarily puts corresponding primary and replica shards on separate nodes. Investigate inconsistent inventory rather than manually relocating processes.

------------------------------------------------------------------------

## 16. Separate Nodes

Better:

``` text
Node 1 -> P1
Node 2 -> R1
```

Now a single-node failure does not remove both copies.

Different nodes protect against losing both copies in one node event, provided the other copy is viable. They do not establish control-plane quorum, endpoint availability, synchronization, or survivor capacity. Multiple shards on one node can be affected simultaneously.

------------------------------------------------------------------------

## 17. Separate Failure Domains

For zone-level resilience:

``` text
AZ-A / Node 1 -> P1
AZ-B / Node 3 -> R1
```

is stronger than:

``` text
AZ-A / Node 1 -> P1
AZ-A / Node 2 -> R1
```

if AZ-A is a credible failure domain.

Placement policy must match the failure model.

Enable and validate rack-zone awareness at the required cluster, node and database levels using the supported procedure. Rack IDs must map to actual independent infrastructure; case differences are not distinct rack IDs. The setting has important lifecycle restrictions: the cluster rack-awareness setting cannot be turned off after enabling and a node's assigned rack ID cannot be changed in place per current documentation. Do not change these in a lab.

**Quorum is a separate gate:** Redis Software uses node-based quorum for cluster decisions; for a stable membership of N voting nodes a majority is floor(N/2)+1. A three-node production design spans three independent same-region zones where zone failure is in scope. Quorum-only nodes vote but cannot host shards/endpoints. No single failure domain should contain a majority of voting nodes for that fault model. A replica in another zone is not enough when loss of one zone removes quorum. See [rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/) and [quorum nodes](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/).

------------------------------------------------------------------------

# Part 8 --- Replication Topology

## 18. Build the Map

Example:

``` text
P1 Node1 AZ-A ---- R1 Node3 AZ-B
P2 Node2 AZ-A ---- R2 Node4 AZ-B
P3 Node3 AZ-B ---- R3 Node1 AZ-A
P4 Node4 AZ-B ---- R4 Node2 AZ-A
```

This map lets an incident responder answer:

``` text
Which copy is active?
Where is the replica?
What happens if Node 1 fails?
What happens if AZ-A fails?
```

This illustrative four-voting-node map uses two zones with two nodes each; losing either zone leaves two of four members, below the majority requirement of three. Even though every partition has a surviving data copy, zone-level service availability is not established. Do not adopt this even-node layout as an HA recommendation. A five-voting-node design distributed 2/2/1 can retain majority after losing either two-node zone, but must still satisfy viable pair, endpoint and capacity requirements. Record expected slot ranges, actual UIDs, roles, sync evidence, domain labels, node membership and proxy bindings. Section 40 models these gates independently.

------------------------------------------------------------------------

# Part 9 --- Synchronization

## 19. Initial Synchronization

A newly created replica must first initialize from its partner, then receive ongoing changes. Until synchronization is verified complete, the presence of a replica process is not proof of usable redundancy.

At the Redis engine level, full synchronization transfers a dataset snapshot and then catches up on buffered/in-flight stream changes. Exact transport, persistence and resource behavior is platform/version-dependent. Large datasets and high write rates can extend the synchronization window and increase memory, disk/I/O, network and CPU demand.

Use the management-plane synchronization status, supported metrics and timestamps; do not run REPLICAOF, SLAVEOF, SYNC/PSYNC or other server-internal replication commands against Redis Software managed shards.

------------------------------------------------------------------------

## 20. Resynchronization

On reconnect, partial resynchronization may be possible when the replica shares the correct replication history and the missing stream still exists in the primary's backlog. Otherwise a full resynchronization may be necessary. Redis Software manages this process; do not manually change replication IDs, force a full sync or restart a shard to reduce lag.

The backlog is a per-shard bounded replication stream history. Current [Redis Software replication documentation](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/) describes automatic backlog sizing as 1% of database size divided by primary-shard count, with a documented 1–250 MB per-shard default range and earlier-version exceptions. Active-Active also has a distinct cross-instance backlog. Use observed configuration rather than assuming the default.

Illustrative sizing: if a shard generates 4 MiB/s of replication stream bytes at peak, 20 seconds of disconnection would generate about 80 MiB (before a safety allowance). A 64 MiB available backlog would hold only about 16 seconds at that rate. This estimate assumes constant generation and available history, does not guarantee partial resync and is not a setting recommendation. Larger backlog consumes memory; assess measured peak rate, expected interruption, spare memory, version constraints, Auto Tiering restrictions and vendor-supported procedures.

Investigate repeated full syncs, link flaps and high write bursts; compare backlog and sync metrics before considering an approved tuning change.

------------------------------------------------------------------------

# Part 10 --- Failover

## 21. Failover Concept

If a normal primary shard or its hosting node fails, Redis Software automatically promotes an eligible corresponding replica when failover conditions permit. Unlike self-managed OSS Redis, the Redis Software cluster orchestrates shard promotion, endpoint/routing updates and replacement copies; do not attempt OSS Sentinel failover or REPLICAOF/SLAVEOF on managed shards.

``` text
Before:    P1 (node A, primary) -> R1 (node B, replica)
Failure:   P1/node A unavailable
Promotion: R1 (node B) now primary, provided failover is viable
Recovery:  eligible replica synchronizes to new primary
```

A returning former primary can become a replica of the new primary under cluster management. Do not assume the old primary automatically takes back the primary role or that recovery is complete as soon as traffic returns. A viable replica, control-plane quorum, endpoint/routing reachability and sufficient survivor resources are all needed. Timing depends on the installed product, failure and health; no universal failover duration is asserted.

------------------------------------------------------------------------

## 22. Failover Is More Than Promotion

An operational failover includes:

``` text
failure detection
role transition
routing update
client behavior
replication state
redundancy restoration
```

Application availability is only one part.

Separate service recovery from protection recovery: the database may become accessible before a new replica finishes syncing. A planned shard promotion tests a different failure mode from sudden node or AZ loss and cannot by itself prove the latter. Use a cluster-managed planned failover workflow only with approval; the `immediate` option of rladmin failover deliberately skips full-sync verification and is not appropriate for this lab.

------------------------------------------------------------------------

# Part 11 --- Client Behavior During Failover

## 23. Clients May Observe Errors

During a failure transition, applications can experience:

``` text
connection reset
timeout
temporary command failure
reconnect
latency spike
```

Client configuration matters:

``` text
connect timeout
socket timeout
connection pool
retry policy
backoff
jitter
idempotency
```

HA architecture must include client behavior.

During client recovery, keep using the documented database endpoint; DNS/connection handling and cluster-aware clients differ by mode (see [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md)). Revalidate TLS on every advertised endpoint, reconnect with bounded pool size and collect errors by type. Do not bypass proxy routing or disable certificate checks to make a failover "work".

------------------------------------------------------------------------

## 24. Retry Amplification

Suppose 500 application instances all receive a Redis timeout and
immediately retry at full speed.

The recovering system can receive a retry storm.

Use:

``` text
bounded retries
backoff
jitter
idempotency awareness
```

where appropriate.

Implement retry budgets and an overall deadline, bounded connection pool, jittered exponential backoff and circuit breaking/load shedding where appropriate. Read retries must tolerate changed data; write retries require idempotency or reconciliation. Distinguish errors before transmission from unknown outcomes after transmission, and coordinate app-level and client-library retry policies to avoid multiplicative retries.

------------------------------------------------------------------------

# Part 12 --- After Failover

## 25. Service Restored Does Not Mean HA Restored

Redis Software distinguishes **database replication** (ordinary primary/replica protection and promotion) from **replica high availability (replica_ha)** (automatic replica recreation/migration after failure).

When both cluster and database replica HA are enabled, the cluster can place a new replica on an eligible node with sufficient DRAM, separate from its primary and satisfying rack/zone constraints. The old primary may recover as a replica, or a new replica can be created by migration. Without replica HA, a promoted shard may remain the only live copy until recovery/replacement. Verify the two levels independently; do not assume UI defaults apply to API, older releases or Kubernetes.

Current [replica HA documentation](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/) describes a default node failure grace period of 10 minutes (30 minutes for containerized Kubernetes deployments), a cluster cooldown default of one hour and a database cooldown default of two hours. These are replica-recreation/migration policy timers, not primary failover or application RTO guarantees. Check actual settings and alerts, eligibility, resource constraints and priority. Do not reduce the timers impulsively to accelerate a recovery. Concurrent loss of both copies is a distinct serious failure with documented replica-HA limitations; never assume migration can reconstruct lost data.

------------------------------------------------------------------------

## 26. Incident Exit Criteria

Do not close a Redis HA incident only because:

``` text
PING works
```

Validate:

``` text
database available
application healthy
all expected primaries healthy
all expected replicas healthy
replication current
placement safe
capacity healthy
alerts cleared
```

Use separate milestones: service restored (validated app success/error/latency), data reconciliation/RPO assessment completed, and full HA restored (expected pairs, current sync, placement, quorum and spare capacity). Record actual times; if protection remains degraded, keep an owned tracked incident or explicit follow-up/risk acceptance with severity and escalation according to policy. Do not report fully recovered HA based only on PING.

------------------------------------------------------------------------

# Part 13 --- Degraded Redundancy

## 27. What It Means

Expected:

``` text
P1 -> R1
```

Observed:

``` text
P1 -> no healthy replica
```

The database may still serve traffic.

But another failure could have greater impact.

Treat degraded redundancy as an operational risk.

A present but unhealthy, stale or synchronizing replica can also mean degraded redundancy. If its status is unverified, classify it as unknown rather than healthy. Track degradation per primary slot group, not just total count of replica processes.

------------------------------------------------------------------------

## 28. Maintenance During Degraded HA

Avoid routine maintenance that removes additional capacity while
redundancy is already degraded unless an approved recovery plan
specifically requires it.

Example:

``` text
Replica missing
+
take another node down
=
increased failure exposure
```

Stop unrelated maintenance, resharding and risky workload changes. Review concurrent faults and remaining eligible nodes/quorum. Use documented maintenance mode only within an approved plan; never restart multiple nodes or stop a majority of members to test failover. If the recovery itself needs maintenance, coordinate vendor support and change authority.

------------------------------------------------------------------------

# Part 14 --- Monitoring Replication

## 29. What to Monitor

Use the cluster UI, alert/event history, scoped status commands and supported metrics collection. Join shard UID, database UID, assigned slots, current role, hosting node, failure domain and scrape/report timestamp. Separate local replication and cross-cluster metrics.

| Local HA signal | Prometheus v1 example | Prometheus v2 equivalent | Interpretation |
| --- | --- | --- | --- |
| Replica link | `redis_master_link_status` | `redis_server_master_link_status` | 1 up, 2 down, 3 none, 99 unknown; evaluate replica role only. |
| Primary replication stream offset | `redis_master_repl_offset` | `redis_server_master_repl_offset` | Bytes; compare consecutive samples on the same shard/history for stream advancement, not lag by itself. |
| Synchronization in progress | `redis_master_sync_in_progress` | `redis_server_master_sync_in_progress` | 1 true, 0 false; correlate with role/state and progress. |
| Replication backlog memory | `redis_mem_replication_backlog` | `redis_server_mem_replication_backlog` | Bytes; compare configured/observed size and memory headroom. |

The mapping is from the [Prometheus v1-to-v2 reference](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v1-to-v2/). Observe installed exporter labels, units, version and scrape freshness; the v2 engine is generally available starting in Redis Software 8.0. Treat missing metrics as unknown, not zero, and do not invent a local lag-time metric by using Replica Of/CRDT ingress-lag fields. A healthy link alone does not prove the replica has applied every acknowledged write. Supplement with supported synchronization state/progress, management alerts and workload evidence. Shard stats can be queried through documented read-only stats resources with the proper scope; do not expose raw secret-bearing API objects.

------------------------------------------------------------------------

## 30. Alerting Philosophy

Useful alerts should identify actionable conditions such as:

``` text
replica unhealthy
replication delayed beyond workload baseline
database redundancy degraded
failover occurred
synchronization not completing
node unavailable
```

Avoid alerting only on raw metrics without operational meaning.

Build alerts around mismatches between expected and healthy replica pairs, sustained link-down/sync, prolonged recovery compared to the workload baseline, stale telemetry, failover events, lack of eligible replica placement and application SLO. Distinguish a burst during planned sync from a stuck sync, and record metric freshness. Establish workload-specific thresholds, durations/severity, notification owner, and alert runbook. Do not set a universal lag or failover duration.

------------------------------------------------------------------------

# Part 15 --- Capacity During Replication

## 31. Replicas Consume Resources

Replication increases resource requirements.

A replicated database requires capacity for:

``` text
primary data
replica data
replication traffic
recovery/synchronization
failover headroom
```

Do not size a replicated database as though replicas were free.

Example: 4 primary shards with 8 GiB measured dataset memory each give 32 GiB of primary data. Replication adds roughly 32 GiB of replica dataset memory (64 GiB combined) before process overhead, fragmentation, backlog, persistence buffers, transient synchronization and failover reserve. Redis Software database memory limits account for primary and replica quotas when replication is enabled; distinguish configured database limits from measured data memory and node-level DRAM/flash and provisional placement capacity. Do not simply use primary memory as cluster sizing.

------------------------------------------------------------------------

## 32. Failure Capacity

Ask:

``` text
If one node disappears,
can remaining nodes:
- serve workload?
- host/recover replicas?
- absorb replication traffic?
- remain below safe CPU/memory/network limits?
```

This is part of HA capacity planning.

Plan N-1 (and required failure-domain scenarios) using the actual eligible node list and per-shard footprints. A quorum-only node is not a replica target. For example, a surviving primary needs a new 8 GiB replica; if the only eligible separate-domain node has 5 GiB usable placement headroom, the replica cannot fit there even if other same-domain nodes have unused RAM. Account for other databases, DRAM, fragmentation, peak requests, replication traffic and synchronization/persistence overhead. See [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md) and current [database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/).

------------------------------------------------------------------------

# Part 16 --- Persistence Interaction

## 33. Replication and Persistence Solve Different Problems

Replication:

``` text
runtime redundancy / availability
```

Persistence:

``` text
durability/restart recovery characteristics
```

Backup:

``` text
recoverable historical copy
```

A production design may use more than one.

Redis Software supports configurable no persistence, AOF fsync policies and periodic snapshots, with version-dependent trade-offs. When AOF and replication are enabled, documented behavior places persistence work on the replica; verify the exact durability guarantee and acknowledgment configuration (Section 14). Do not equate AOF every-second with a hard one-second business RPO or scheduled snapshot with guaranteed backup completion. Independently monitor scheduled exports/backups, retention, completeness per shard, restore tests and recovery time. Cross-region DR and logical recovery are separate design decisions.

------------------------------------------------------------------------

## 34. Logical Corruption

Example:

``` text
bad deployment overwrites 1 million cache/state keys
```

Replication can faithfully reproduce the bad writes.

Persistence may also preserve the resulting bad state.

Historical recovery requires a separate recovery strategy when the
workload needs it.

Stop the bad writer under approved incident procedure, identify the affected time range and data sources, preserve evidence and avoid further destructive writes. Restore a validated backup to a separate isolated database, compare against the authoritative source and plan reconciliation/cutover with the data and application owners; never overwrite production automatically.

------------------------------------------------------------------------

# Hands-On Lab

## 35. Lab Safety

Sections 36–39 and 41–44 are optional read-only inspections of an explicitly authorized, disposable standard Redis Software test database. Section 40 is offline and requires only Python 3.10+; it can be completed before the management lab and does not need credentials.

Confirm the management cluster identity, installed release, permissions, database numeric UID, ordinary (non-Active-Active) database type and expected replication configuration with the owner. Use a scoped read identity on an authorized management host or management REST endpoint, not a data-plane password or internal shard connection. Do not paste unredacted management output into tickets.

No lab step changes replica HA, persistence, membership, placement or failure state. Sections 45–54 are tabletop planning only here. A separate approved HA test for the actual release may be scheduled later; no forced process or node termination, immediate failover, destructive commands or production changes are required.

------------------------------------------------------------------------

## 36. Lab 1 --- Confirm Database Replication

On the authorized Redis Software management node, inspect the database status and node inventory; verify the intended database UID against the approved inventory.

``` bash
rladmin status databases
rladmin status nodes
```

After confirming the target, provide the exact positive numeric UID (without the db: prefix) in the same shell.

``` bash
if read -r -p "Approved test database UID: " DB_UID &&
   [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info db "db:$DB_UID"
else
  unset DB_UID
  echo "Invalid or unconfirmed database UID; stop the lab" >&2
fi
```

Record timestamp, installed platform and database engine versions, UID, database status, primary count (SHARDS in database status), replication and database replica HA settings. Inspect control-plane and cluster policy using authorized read-only tools; for example `rladmin info cluster` shows actual replica-HA configuration. Do not share full info output because it may contain sensitive configuration. Replication enabled is desired state, not proof of healthy replicas.

------------------------------------------------------------------------

## 37. Lab 2 --- Inspect Shards

Use the supported status command scoped to the confirmed database. `rladmin info shard` is not a supported info resource.

``` bash
if [[ "${DB_UID:-}" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status shards db "db:$DB_UID"
else
  echo "Missing/invalid database UID; no command run" >&2
fi
```

| Shard UID | Database UID | Role | Node | Assigned slots | Status |
| --- | --- | --- | --- | --- | --- |
| — | — | primary (master) | — | — | — |
| — | — | replica (slave) | — | — | — |

Capture current output and UTC report timestamp. Master/slave are legacy field names for primary/replica. Use documented management synchronization state and metrics (Section 29); an OK/active status alone is not proof of replication freshness.

------------------------------------------------------------------------

## 38. Lab 3 --- Pair Primary and Replica

Use [Chapter 06, Section 42](06-redis-enterprise-nodes-shards-proxies-placement.md#42-lab-5-pair-primaries-and-replicas) as the read-only candidate-pair workflow (or manually join on database UID and assigned slot range for a stable topology).

| Slot range / partition | Primary UID/node | Replica UID/node | Role/status | Sync evidence |
| --- | --- | --- | --- | --- |
| expected partition 1 | — | — | — | — |
| expected partition 2 | — | — | — | — |

Check unique shard IDs, one expected primary and one expected replica per logical partition (ordinary replication enabled), different nodes, healthy roles, current and complete synchronization, and complete, non-overlapping primary slot ownership under the actual hash policy. Do not pair merely by adjacent numeric UIDs or matching shard count. Candidates with missing/duplicate roles, unknown slots, stale reports or a topology change need review; rerun the inventory after the state stabilizes. The Chapter 06 pairing helper is not proof of sync or full slot coverage.

------------------------------------------------------------------------

## 39. Lab 4 --- Failure-Domain Check

Join each node UID with the actual failure-domain inventory (including rack/zone configuration and infrastructure placement). Check rack-awareness settings, physical dependencies, majority of voting nodes per domain, proxy/endpoint bindings and eligible survivor capacity.

| Partition | Primary domain | Replica domain | Separation | Evidence timestamp |
| --- | --- | --- | --- | --- |
| partition 1 | — | — | unknown | — |
| partition 2 | — | — | unknown | — |

Any absent domain label or ambiguous mapping is unknown, not a pass. Compare rack IDs case-insensitively. A different rack ID alone cannot prove that endpoints, network, power and control-plane quorum will survive. Do not move any shard in this lab.

------------------------------------------------------------------------

## 40. Lab 5 --- Node Failure Impact Matrix

**Offline failure-impact model.** Complete this before any live HA test. The following Python 3.10+ program models an ordinary database with explicitly specified voting membership and candidate data placement. It assumes all remaining voters can communicate, no concurrent failure or migration, stable slots, and externally verified ready/not-ready copies. It does not predict actual service, election, replica freshness, durability, RPO/RTO, endpoint behavior or capacity. Quorum-only members can be listed in the voting set, but copies must reside on data-eligible nodes.

Save as `replica_impact.py`.

``` python
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Node:
    domain: str
    data_eligible: bool = True


@dataclass(frozen=True)
class Copy:
    node: str
    ready: bool


@dataclass(frozen=True)
class Pair:
    partition: str
    primary: Copy
    replica: Copy | None


@dataclass(frozen=True)
class Result:
    quorum: bool
    promotion_candidates: tuple[str, ...]
    primary_retained: tuple[str, ...]
    unavailable: tuple[str, ...]
    degraded: tuple[str, ...]


def analyze(nodes: dict[str, Node], pairs: tuple[Pair, ...],
            failed_nodes: set[str]) -> Result:
    """Conservative snapshot: candidates, not proof of service."""
    if not nodes or not pairs or failed_nodes - nodes.keys():
        raise ValueError("Missing inventory, pairs, or unknown failed node")
    if any(not n.domain.strip() for n in nodes.values()):
        raise ValueError("Unverified failure domain")
    partitions = [p.partition for p in pairs]
    if any(not p.strip() for p in partitions) or len(set(partitions)) != len(pairs):
        raise ValueError("Missing/duplicate partition")
    for pair in pairs:
        for copy in (pair.primary, pair.replica):
            if copy is None:
                continue
            if copy.node not in nodes or not nodes[copy.node].data_eligible:
                raise ValueError("Copy on unknown or quorum-only node")

    # Model stable voting membership, not the live platform election.
    quorum = len(nodes) - len(failed_nodes) >= len(nodes) // 2 + 1
    promote, retained, unavailable, degraded = [], [], [], []

    def alive(copy: Copy | None) -> bool:
        return copy is not None and copy.ready and copy.node not in failed_nodes

    for pair in pairs:
        primary_ok, replica_ok = alive(pair.primary), alive(pair.replica)
        if primary_ok:
            retained.append(pair.partition)
        elif replica_ok:
            # No assertion that actual promotion has occurred.
            if quorum:
                promote.append(pair.partition)
            else:
                unavailable.append(pair.partition)
        else:
            unavailable.append(pair.partition)

        separate_nodes = (
            pair.replica is not None and pair.primary.node != pair.replica.node
        )
        separate_domains = (
            pair.replica is not None
            and nodes[pair.primary.node].domain.casefold()
            != nodes[pair.replica.node].domain.casefold()
        )
        if not (primary_ok and replica_ok and separate_nodes and separate_domains):
            degraded.append(pair.partition)

    return Result(quorum, tuple(promote), tuple(retained),
                  tuple(unavailable), tuple(degraded))


def domain_loss(nodes: dict[str, Node], domain: str) -> set[str]:
    lost = {uid for uid, node in nodes.items()
            if node.domain.casefold() == domain.casefold()}
    if not lost:
        raise ValueError("Unknown domain")
    return lost


def report(label: str, result: Result) -> None:
    print(label, "quorum:", result.quorum,
          "promotion candidates:", result.promotion_candidates,
          "primary retained:", result.primary_retained,
          "no usable primary/promotion:", result.unavailable,
          "degraded or placement risk:", result.degraded)


def expect_invalid(nodes: dict[str, Node], pairs: tuple[Pair, ...],
                   failed_nodes: set[str]) -> None:
    try:
        analyze(nodes, pairs, failed_nodes)
    except ValueError:
        return
    raise AssertionError("Invalid inventory accepted")


def main() -> None:
    nodes = {"n1": Node("AZ-A"), "n2": Node("AZ-B"), "n3": Node("AZ-C")}
    pairs = (
        Pair("P1", Copy("n1", True), Copy("n2", True)),
        Pair("P2", Copy("n3", True), Copy("n1", True)),
    )
    healthy = analyze(nodes, pairs, set())
    assert healthy == Result(True, (), ("P1", "P2"), (), ())
    failed = analyze(nodes, pairs, {"n1"})
    assert failed == Result(True, ("P1",), ("P2",), (), ("P1", "P2"))
    assert analyze(nodes, pairs, domain_loss(nodes, "az-a")) == failed

    not_ready = (replace(pairs[0], replica=Copy("n2", False)), pairs[1])
    bad = analyze(nodes, not_ready, {"n1"})
    assert bad.quorum and bad.unavailable == ("P1",)
    no_replica = (replace(pairs[0], replica=None), pairs[1])
    assert analyze(nodes, no_replica, set()).degraded == ("P1",)
    two_fail = analyze(nodes, pairs, {"n1", "n3"})
    assert not two_fail.quorum and two_fail.unavailable == ("P1", "P2")

    # Two zones with two votes apiece: after losing one, no majority.
    four = {"a1": Node("A"), "a2": Node("A"),
            "b1": Node("B"), "b2": Node("B")}
    four_pairs = (Pair("P1", Copy("a1", True), Copy("b1", True)),)
    four_loss = analyze(four, four_pairs, domain_loss(four, "A"))
    assert not four_loss.quorum and four_loss.unavailable == ("P1",)

    # Five voters across domains 2/2/1; one can be quorum-only.
    five = {**four, "q1": Node("C", data_eligible=False)}
    five_loss = analyze(five, four_pairs, domain_loss(five, "A"))
    assert five_loss.quorum and five_loss.promotion_candidates == ("P1",)
    same_domain = (Pair("P1", Copy("a1", True), Copy("a2", True)),)
    assert analyze(five, same_domain, set()).degraded == ("P1",)
    assert analyze(five, same_domain, domain_loss(five, "A")).unavailable == ("P1",)
    colocated = (Pair("P1", Copy("a1", True), Copy("a1", True)),)
    assert analyze(five, colocated, set()).degraded == ("P1",)
    unready_primary = (Pair("P1", Copy("n1", False), Copy("n2", True)),)
    assert analyze(nodes, unready_primary, set()).promotion_candidates == ("P1",)

    expect_invalid(nodes, pairs, {"n9"})
    expect_invalid(nodes, (pairs[0], pairs[0]), set())
    expect_invalid({**nodes, "n4": Node("")}, pairs, set())
    expect_invalid(five, (Pair("P1", Copy("q1", True), None),), set())
    expect_invalid(nodes, (Pair("P1", Copy("n9", True), None),), set())
    expect_invalid({}, (), set())
    try:
        domain_loss(nodes, "missing")
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown domain accepted")

    report("Healthy three-node model", healthy)
    report("Loss of n1", failed)
    report("Loss of zone with four voters", four_loss)
    report("Loss of zone with five voters", five_loss)
    print("19 scenario and invalid-input checks passed")


if __name__ == "__main__":
    main()
```

``` bash
python3 replica_impact.py
```

Use ordinary Python execution (no optimization flags that disable asserts). The offline review passed all 19 scenario and invalid-input checks. Expected: model assertions pass; losing n1 in the three-node layout leaves a majority, P1 has a possible promotion and P2 retains a primary, but both partitions are degraded. Losing zone A in the four-node layout loses quorum, even with a surviving replica. Adding a correctly placed fifth voter improves the quorum scenario without adding data capacity. The model labels a ready surviving primary separately even if quorum is lost; never interpret that label as database availability. A same-domain pair is flagged even during normal operation, because this exercise assumes zone separation is required.

Build your own matrix from the approved inventory (separate calculation, no automatic import of raw management API data):

| Failure | Quorum | Primary promotion candidates | Missing/degraded replicas | Proxy/endpoint and capacity assessment |
| --- | --- | --- | --- | --- |
| Node n1 (synthetic three-node model) | yes | P1 | P1, P2 | independent check required |
| Zone A (four voters 2/2) | no | none | P1 | no HA conclusion |
| Zone A (five voters 2/2/1) | yes | P1 | P1 | independent check required |

Document additional real readiness gates: current synchronization, verified slot coverage, surviving endpoint placements, eligible capacity for replica recreation, configured grace/cooldown, monitoring, persistence, application client and quorum network connectivity. This is static impact analysis, not failure injection or a reliability simulator.

------------------------------------------------------------------------

# Part 17 --- API Inspection

## 41. Database API

Use the GET-only TLS-validated management helper from [Chapter 05, Section 54](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety). Follow its complete setup in a fresh authorized management session: verify the host/CA, enter scoped management credentials at the prompt, confirm database UID, use documented GET allowlist, handle non-2xx/TLS/JSON errors, and restrict output to projected scalar fields. Do not embed passwords in shell history, use `curl -k`, or log full database JSON. Data-plane ACL credentials are separate.

The supported database resource is GET /v1/bdbs/{uid}. After setting up the helper and confirming DB_UID matches the target:

``` bash
api_inspect database
```

Inspect available projected configuration, including database identity, primary shard count, replication, status and persistence. Verify replica HA policy at both cluster and database levels through the supported status/configuration view. Do not treat a missing field as false or assume desired state proves runtime readiness. Cross-check UI/status and release-specific BDB object fields.

------------------------------------------------------------------------

## 42. Shards API

Use the same approved Chapter 05 helper and confirmed target UID. The documented GET /v1/shards resource is filtered locally by selected database UID in the helper; do not print the raw cluster-wide response.

``` bash
api_inspect shards &&
api_inspect nodes
```

The shard projection includes UID, BDB UID, node UID, role, assigned slots, status, detailed_status and report_timestamp. Compare current reports with the expected topology; obtain authorized sync status/progress from supported monitoring or the documented shard object's sync field (projection may omit it). Avoid logging raw nested redis_info or configuration data. To inspect time-series shard statistics, use documented GET /v1/shards/stats/{uid} with approved read permissions and bounded time/metric scope. Only GET is required for this chapter.

------------------------------------------------------------------------

# Part 18 --- Replication Health Worksheet

## 43. Baseline

Complete:

``` text
Database:
Primary shards:
Expected replicas:
Healthy replicas:
Failure domains:
Current synchronization:
Replication alerts:
Last failover:
Current node health:
Capacity headroom:
```

Also capture endpoint and TLS identity, installed release/engine, actual replica HA policy (cluster and database), grace and cooldown, backlog size, data and control-plane failure domains, quorum membership/eligibility, latest report/scrape timestamp, persistence, and app success/latency. Record units and period for every metric.

------------------------------------------------------------------------

## 44. Pair-Level Baseline

| Pair / slot range | Primary UID/node/domain | Replica UID/node/domain | Sync/progress timestamp | Healthy and separate? |
| --- | --- | --- | --- | --- |
| expected partition 1 | unknown | unknown | unknown | unknown |
| expected partition 2 | unknown | unknown | unknown | unknown |

Reconcile expected primary count with distinct coverage and required replica pairs. Record link state, sync phase and any lag metric with units and history; distinguish missing evidence from 0 or false. Use a snapshot collected over a short comparable interval and re-check after role changes. Redact customer labels and credentials.

------------------------------------------------------------------------

# Failure Injection / Tabletop

All six scenarios are discussion and offline modeling only. Do not stop nodes, disrupt networking, change failure domains, pause replication, create a retry storm or generate load as part of these exercises.

## 45. Failure 1 --- Primary Node Loss

Scenario:

``` text
P1 -> Node 1
R1 -> Node 3

Node 1 fails.
```

Answer:

``` text
Is R1 healthy?
What role transition is expected?
What might clients observe?
Is another replica eventually required?
Does Node 3 have capacity?
```

Expected model: if quorum is available and R1 is ready, the platform can promote it. Other partitions on the failed node may lose replicas. Verify separately endpoint reachability, app SLO, reconciliation of ambiguous/acknowledged writes, remaining primary capacity and eligible replica restoration. If R1 is not usable or quorum is lost, escalate under the supported recovery procedure rather than forcing promotion.

------------------------------------------------------------------------

## 46. Failure 2 --- Replica Node Loss

Scenario:

``` text
P1 -> Node 1
R1 -> Node 3

Node 3 fails.
```

The primary may continue serving.

But:

``` text
redundancy is degraded
```

Required action:

``` text
restore replica protection
```

not:

``` text
ignore because application is healthy
```

Confirm that P1 remains healthy and normal app traffic continues. Check cluster and database replica HA, timers, placement/capacity and current recovery alerts; restoration is not guaranteed immediately. Mark the partition degraded throughout.

------------------------------------------------------------------------

## 47. Failure 3 --- Same Failure Domain

Scenario:

``` text
P1 -> Node 1 / AZ-A
R1 -> Node 2 / AZ-A
```

Failure:

``` text
AZ-A unavailable
```

Both copies may be affected.

Lesson:

``` text
node separation != zone separation
```

This pair placement is a conceptual anti-pattern for a zone-loss requirement. Verify real infrastructure domains, node-vote distribution, endpoint bindings and eligible replacement domains. Run the offline Section 40 domain-loss calculation before considering deployment changes.

------------------------------------------------------------------------

## 48. Failure 4 --- Lag Before Failure

Timeline:

``` text
T1 client writes A
T2 primary acknowledges A
T3 replica is behind
T4 primary fails
```

Question:

``` text
Could the promoted state differ from the last acknowledged client state?
```

The answer depends on the exact replication guarantees and failure
timing.

This is why RPO must be based on documented product behavior, not
assumption.

Yes, in the default asynchronous write path an acknowledged write can be absent from the new primary if it was not replicated to that surviving copy. For an actual test, distinguish acknowledged writes from timeout-ambiguous writes and reconcile with a durable independent journal; do not estimate lost writes solely from replication lag or use WAIT as an unconditional guarantee.

------------------------------------------------------------------------

## 49. Failure 5 --- Retry Storm During Failover

Scenario:

``` text
1,000 clients
timeout
immediate retry
immediate retry
immediate retry
```

Potential impact:

``` text
connection surge
CPU surge
network surge
recovery slowdown
duplicate non-idempotent operations
```

Review:

``` text
backoff
jitter
retry limits
idempotency
```

Use a single application-level retry budget, idempotent operation IDs or reconciliation, jittered backoff, a capped pool and appropriate overload control. Do not simulate this by launching uncontrolled requests; reason with capped workloads in a separately approved isolated exercise.

------------------------------------------------------------------------

## 50. Failure 6 --- Replica Cannot Be Recreated

Scenario:

``` text
database serving after failover
new replica remains unavailable
```

Investigate:

``` text
cluster capacity
node health
placement constraints
failure-domain availability
memory
recovery status
```

Do not declare HA restored.

Check grace/cooldown state, cluster and database replica HA, independent eligible node/DRAM and rack requirements, quorum and concurrent failures. Examine supported alerts for migration started, delayed or no eligible node. Do not tune cooldowns, disable rack awareness or force an unsupported migration just to clear the alert.

------------------------------------------------------------------------

# Part 19 --- Optional Controlled HA Test

## 51. Test Only With Approval

A controlled HA exercise is a separate change, not an executable requirement of this chapter. Obtain explicit application/data owner and DBRE/change approval for a dedicated isolated test cluster, documented exact version, target database and primary shard UID, verified current replica and sync, quorum, spare resources, monitoring, restore and contingency procedures. Define success, stop-before-start criteria, failure/reconciliation criteria and named decision owners.

The product supports planned primary-to-replica promotion with the documented [rladmin failover](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/failover/) command or [shard failover REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/actions/failover/) (asynchronous action status; multi-shard request has dry-run support where documented). These are state-changing actions, not part of the read-only lab. A dry run is not proof of actual survival. Use the approved target-specific procedure only after all gates pass. Never use the `immediate` option (skips sync verification) for routine planned testing, and do not combine independent unplanned failure scenarios into one change. Planned promotion differs from sudden node or zone failure.

No live failover, force promotion, process kill, network partition injection or production exercise is performed in this tutorial.

------------------------------------------------------------------------

## 52. Capture Before Test

Record:

``` text
database health
primary/replica map
node health
latency
error rate
ops/sec
replication state
client connections
```

Record separate baseline and acceptance criteria for app p95/p99, successful request rate, errors, client reconnect deadlines, sync evidence and expected HA recovery. In a separately approved test, use a dedicated run-specific synthetic dataset with TTL and known ownership (Chapter 07 lab pattern). Maintain an independent durable journal of synthetic operation IDs, acknowledged replies, ambiguous outcomes and timestamps; use only bounded representative traffic. Capture signed-off RPO/RTO targets and baseline backup/restore evidence. Do not send a write probe to customer keys.

------------------------------------------------------------------------

## 53. During Test

Observe:

``` text
failure detection
client errors
role changes
database availability
latency
replication state
```

Record timestamps.

Observe through supported admin and application interfaces; do not manually route to an internal replica or disable TLS. Record when fault/change starts, when primary role changes, when authenticated app requests meet SLO, and when replica protection returns. If correctness, quorum or safety conditions fail, stop further test actions and synthetic traffic according to the approved contingency plan; never force another promotion to undo the first. Verify task completion and consult support as needed.

------------------------------------------------------------------------

## 54. After Test

Validate:

``` text
application recovered
database healthy
primary roles healthy
replicas restored
failure-domain separation healthy
latency baseline restored
alerts cleared
```

Reconcile the independent journal with recovered synthetic state, distinguishing missing acknowledged writes from ambiguous operations and duplicates; account for designed TTL expiry and subsequent mutations so absence is not automatically counted as loss. Record actual service recovery time, observed recovery-point exposure, time to full protection and test limitations. Confirm a ready replica for every primary, healthy placement, majority and eligible capacity. Restore pre-test operating intent through approved steps only; verify and clean confirmed synthetic keys using exact manifest or let TTL expire. Do not claim the RPO/RTO of untested faults from this single planned promotion.

------------------------------------------------------------------------

# Troubleshooting

## 55. Replica Unhealthy

Check:

``` text
replication enabled
replica state
primary state
hosting node
node capacity
network
placement
synchronization status
recent failover
recent maintenance
```

Use scoped `rladmin status shards db db:<id>` and current supported sync metrics; distinguish replica process inactive/down, link down, synchronization in progress, missing reports or no eligible placement. Review database and cluster replica HA, grace/cooldown and alerts. Do not run REPLICAOF/SLAVEOF or restart processes to force a fix.

------------------------------------------------------------------------

## 56. Replication Lag Elevated

Investigate:

``` text
primary write rate
network
replica CPU
node CPU
memory pressure
recovery/synchronization
large writes
background activity
```

Compare against the database's normal baseline.

Verify units and current role before diagnosing offset/progress; a primary offset alone measures stream position, not lag. Compare write-stream bytes, link state, backlog memory/history, full versus partial synchronization where available, resource pressure, and scrape freshness. Use supported application throttling if required. Repeated full syncs warrant vendor-supported review; do not blindly increase backlog or change persistence.

------------------------------------------------------------------------

## 57. Frequent Failovers

Check:

``` text
node stability
network instability
resource saturation
platform alerts
maintenance activity
infrastructure health
```

Failover is a protection mechanism, not a normal steady-state workload
pattern.

Correlate failover events with control-plane quorum membership, network and node-health history, replica readiness, resource pressure and maintenance. Preserve timestamps and escalate repeated transitions or stability loss. Do not manually promote a shard while platform recovery is active.

------------------------------------------------------------------------

## 58. Application Errors During Failover

Review:

``` text
connection timeout
socket timeout
connection pool
retry count
retry interval
backoff
jitter
idempotency
DNS/endpoint usage
```

The Redis platform and client behavior must be evaluated together.

Use the application endpoint and mode-appropriate cluster-aware client where applicable; verify TLS and hostnames on discovered proxy endpoints. Check whether failures precede or follow command transmission, classify ambiguous writes for reconciliation, and compare successful request/latency SLO. Do not multiply client-library and application retries.

------------------------------------------------------------------------

## 59. Database Healthy but Replica Missing

Treat as:

``` text
service available
HA degraded
```

Prioritize redundancy restoration according to service criticality.

Check the exact missing slot range and whether a candidate copy is currently syncing, placement-blocked, grace/cooldown delayed, or suppressed by another fault. Check actual cluster/database replica-HA settings and documented alerts. Maintain an accountable incident with a restoration deadline or explicit approved risk acceptance; defer unrelated maintenance.

------------------------------------------------------------------------

## 60. Replica on Wrong Failure Domain

Check:

``` text
rack/zone configuration
node metadata
available capacity
placement constraints
recent cluster change
```

Do not manually force unsupported placement changes.

Follow documented Redis Enterprise procedures.

Compare rack IDs case-insensitively with actual physical topology. Check that the required policies were enabled at cluster/node/database levels and validate quorum-only node and endpoint placement. Some rack-zone configuration is irreversible in place; plan supported correction/migration with change approval rather than altering labels during an incident.

------------------------------------------------------------------------

# Part 20 --- Replication Incident Runbooks

## 61. Runbook --- Primary Failure

``` text
1. Record incident timestamp.
2. Identify database.
3. Identify failed primary shard.
4. Identify hosting node.
5. Identify replica.
6. Confirm replica health.
7. Observe HA transition.
8. Validate database endpoint.
9. Validate application traffic.
10. Check client errors/retries.
11. Confirm active shard role.
12. Check remaining cluster capacity.
13. Confirm replacement redundancy is being restored.
14. Validate new primary/replica placement.
15. Confirm replication healthy.
16. Close only after HA protection is restored.
```

Page the owner for actual unavailability, lost quorum, missing viable copy or data-correctness risk. Use read-only status and events first, coordinate application retry reduction and preserve an independent operation journal where available. Do not bypass the platform with forced failover or start an unsupported topology change. If both copies are unavailable, follow the version-specific recovery/restore procedure with support. Mark service restoration and full HA restoration separately; reconcile acknowledged-write exposure before closure.

------------------------------------------------------------------------

## 62. Runbook --- Replica Failure

``` text
1. Identify database.
2. Identify failed replica.
3. Identify corresponding primary.
4. Confirm primary healthy.
5. Mark database as degraded HA.
6. Identify failed node/domain.
7. Check cluster capacity.
8. Check synchronization/recovery.
9. Avoid unnecessary maintenance.
10. Restore replica protection.
11. Validate placement.
12. Validate replication health.
13. Clear degraded-HA condition.
```

If the surviving primary is unready or there is another infrastructure fault, escalate immediately. Confirm cluster and database replica HA and grace/cooldown, eligibility, rack policy, DRAM and current sync progress. Do not change policy/timers or take another node down solely to recreate a replica; obtain approval and support if automatic recovery is blocked.

------------------------------------------------------------------------

## 63. Runbook --- Replication Lag

``` text
1. Identify database.
2. Identify affected replica.
3. Capture lag metric.
4. Compare historical baseline.
5. Capture primary write rate.
6. Check primary CPU.
7. Check replica CPU.
8. Check node network.
9. Check memory pressure.
10. Check synchronization activity.
11. Check large/burst writes.
12. Check infrastructure/network events.
13. Stabilize workload if necessary.
14. Confirm lag returns to normal.
15. Review RPO exposure if incident was significant.
```

Record comparable role/offset history and units, last update and exporter version, link state, sync phase, backlog and application write rate. If the replica is behind and not keeping up, use approved workload stabilization and investigate network/resource constraint; never interpret a reconnect or offset reset as lag improvement. Note business exposure and confirm actual replica readiness before closing.

------------------------------------------------------------------------

## 64. Runbook --- Post-Failover HA Validation

``` text
1. Confirm database endpoint healthy.
2. Confirm application transactions healthy.
3. List primary shards.
4. List replica shards.
5. Pair primaries and replicas.
6. Confirm all expected replicas exist.
7. Confirm replication healthy.
8. Confirm failure-domain separation.
9. Confirm node CPU/memory headroom.
10. Confirm latency baseline.
11. Confirm error rate baseline.
12. Confirm no recovery alert remains.
13. Update topology diagram.
14. Record failover timeline.
```

For each partition verify expected slot coverage, unique primary and replica IDs, separate failure domains and current sync; confirm cluster quorum, eligible capacity and endpoint/TLS status. Compare application metrics over matching windows, reconcile ambiguous/missing acknowledged operations, check persistence/backup status, and track degraded protection explicitly until recovered. Keep sanitized evidence, timings, actual RPO/RTO assessment, owner and sign-off.

------------------------------------------------------------------------

# Part 21 --- RPO and RTO

## 65. RPO

Recovery Point Objective (RPO) is the maximum acceptable amount of data loss, expressed as a time window before the disruption. It is a business-approved target, not the frequency of a backup or an offset-gap metric.

Examples: a cache rebuilt from its source may accept loss of all cached data, whereas critical workflow state may require near-zero or zero loss under specified failures. A zero-RPO requirement does not mean the default asynchronous Redis path satisfies it; design an appropriately durable authority/reconciliation mechanism and validate each failure scenario with the owner.

Illustration: if a failure starts at 10:00:30 UTC and the latest complete recoverable application state is 10:00:25 UTC, the observed recovery-point age is five seconds, provided those times refer to a complete consistent business state. In a sharded database, gaps may be noncontiguous; verify actual acknowledged operations across partitions, not just the timestamp of one surviving write. Missing data due to prior logical corruption or expiry needs separate analysis. Do not infer RPO from AOF schedule, lag time or WAIT alone.

------------------------------------------------------------------------

## 66. RTO

Recovery Time Objective (RTO) is the maximum acceptable duration of disruption until the agreed service is restored. Define the start event, affected operation and measurable recovery threshold (for example a sustained application success/latency window). Include detection, role transition, routing/endpoint changes, TLS/client reconnection, any restore/reconciliation and validation. For example, if a hypothetical service interruption starts at 10:00:30 UTC and the agreed service acceptance gate is met at 10:01:15 UTC, the observed service recovery time is 45 seconds. If full replica protection returns at 10:12:00 UTC, HA-restoration time is a separate 11 minutes 30 seconds. These values are illustrative, not Redis Software performance guarantees.

Record both service RTO and protection-restoration expectations. Grace and cooldown can affect replica recreation but cannot substitute for measured service recovery. Measure against the agreed fault model, workload and client behavior.

------------------------------------------------------------------------

## 67. Map Architecture to Objectives

Use a failure-specific matrix instead of a single universal HA claim.

| Failure model | Mechanism to evaluate | Required evidence |
| --- | --- | --- |
| Primary process/node loss | Local replication, promotion, client reconnect, replica recreation | Candidate readiness, measured app outage and write reconciliation |
| Rack/zone loss | Failure-domain separation, control-plane quorum, endpoint survival, capacity | Domain failure impact and an approved representative test |
| Whole cluster/region unavailable | Supported cross-cluster DR or authoritative rebuild/restore | Independent recovery target, cross-region data recovery tests |
| Bad write or deletion | Independently retained backup, authoritative data and isolated restore/reconciliation | Restore completeness, timing and owner sign-off |

Write the business RPO, RTO and replica-restoration objective for each failure, note whether the proposed design meets it, and cite measured or pending evidence. No single local failover proves region or corruption recovery.

------------------------------------------------------------------------

# Part 22 --- Production Replication Review

## 68. Design Template

``` text
Database:
Business criticality:
Primary shards:
Replication enabled:
Replica count/model:
Failure domains:
Persistence:
Backup:
RPO:
RTO:
Peak write rate:
Replication lag baseline:
Client timeout:
Retry policy:
Backoff/jitter:
Failover test frequency:
Last HA test:
Monitoring:
Alerts:
Runbook:
Owner:
```

Include product/engine version, standard/OSS API/cross-cluster mode, voting membership/quorum-only nodes, eligible failure domains, cluster/database replica HA settings, actual grace/cooldown, backlog and sync thresholds, peak replica/persistence headroom, separate service/protection recovery objectives, WAIT/WAITAOF policy where supported, acknowledgment-shortfall handling and independent backup/restore evidence. Record application/data owners, change approver and support escalation.

------------------------------------------------------------------------

## 69. Anti-Patterns

Avoid:

``` text
replication disabled for critical workload without documented reason
primary and replica in same failure domain
assuming replica equals backup
assuming HA means zero data loss
no replication monitoring
no degraded-HA alert
no spare capacity
no client retry strategy
unbounded retry storms
closing incident before redundancy restored
never testing failover
```

Also avoid treating WAIT success as consensus or shortfall as rollback, deriving loss seconds from a byte offset, using Replica Of/CRDT metrics as local replica lag, assuming automatic replacement without eligible capacity, using quorum-only nodes as data capacity, using rladmin immediate for routine testing, and storing management credentials in shell commands.

------------------------------------------------------------------------

# Production Acceptance

## 70. Replication Acceptance Checklist

-   [ ] Replication requirement documented.
-   [ ] Primary shard count documented.
-   [ ] Replica topology documented.
-   [ ] Primary/replica node separation validated.
-   [ ] Failure-domain separation validated.
-   [ ] Replication health monitoring available.
-   [ ] Lag/progress monitoring available where supported.
-   [ ] Degraded-HA alert configured.
-   [ ] Failover alert configured.
-   [ ] Node failure alert configured.
-   [ ] Capacity for failover reviewed.
-   [ ] Capacity for replica recreation reviewed.
-   [ ] Persistence strategy documented.
-   [ ] Backup strategy documented.
-   [ ] RPO documented.
-   [ ] RTO documented.
-   [ ] Client timeout policy documented.
-   [ ] Client retry policy documented.
-   [ ] Backoff/jitter reviewed.
-   [ ] Non-idempotent retry risk reviewed.
-   [ ] Primary-failure runbook available.
-   [ ] Replica-failure runbook available.
-   [ ] Replication-lag runbook available.
-   [ ] Post-failover validation runbook available.
-   [ ] Controlled HA test completed or scheduled according to policy.

- [ ] Product/engine release and database type verified; replication and replica HA configuration captured at cluster/database levels.
- [ ] Majority survives each required failure domain; endpoint bindings and survivor eligibility validated.
- [ ] Expected slot coverage, pair readiness and report freshness verified.
- [ ] Client acknowledgment/retry/reconciliation contract validated; RPO/RTO evidence is specific to fault model.
- [ ] Restore test and backup completeness documented for historical recovery.
- [ ] Service recovery and full protection recovery milestones independently tracked.

All environment-specific gates remain pending until the owner records live evidence; this chapter's review does not certify an environment.

------------------------------------------------------------------------

# Knowledge Validation

## 71. Questions

You should be able to answer:

1.  Why is replication used?
2.  What is a primary shard?
3.  What is a replica shard?
4.  Why is a primary role not permanently tied to one node?
5.  Why is replication not backup?
6.  What is replication lag?
7.  Why can lag matter during primary failure?
8.  What is the difference between availability and durability?
9.  Why should zero-data-loss guarantees not be assumed?
10. Why should primary and replica be on separate nodes?
11. Why may separate nodes still be insufficient for zone resilience?
12. What is initial synchronization?
13. What is resynchronization?
14. What resources can synchronization consume?
15. What happens conceptually during failover?
16. What can clients observe during failover?
17. Why can retries create a recovery storm?
18. Why is service recovery not the same as HA restoration?
19. What is degraded redundancy?
20. Why should maintenance generally be avoided during degraded HA?
21. What replication signals should be monitored?
22. Why do replicas require capacity planning?
23. How are replication, persistence, and backup different?
24. What is RPO?
25. What is RTO?
26. Why must RPO/RTO be tested rather than assumed?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 72. Lab Completion

-   [ ] Confirmed database replication state.
-   [ ] Inspected shard roles.
-   [ ] Paired primaries and replicas.
-   [ ] Verified node separation.
-   [ ] Reviewed failure-domain separation.
-   [ ] Built node failure impact matrix.
-   [ ] Reviewed database API.
-   [ ] Reviewed shard API.
-   [ ] Created replication health baseline.
-   [ ] Completed primary-node-loss tabletop.
-   [ ] Completed replica-node-loss tabletop.
-   [ ] Completed same-domain failure exercise.
-   [ ] Reviewed replication-lag failure window.
-   [ ] Reviewed retry-storm scenario.
-   [ ] Reviewed replica-recreation failure.
-   [ ] Reviewed controlled HA test procedure.
-   [ ] Reviewed primary-failure runbook.
-   [ ] Reviewed replica-failure runbook.
-   [ ] Reviewed lag runbook.
-   [ ] Reviewed post-failover acceptance procedure.

Record separate tracks:
- Offline: failure-impact model scenario and invalid-input assertions; tabletop risk and runbook review.
- Live read-only (optional): approved UID/version, sanitized status/API projection, pair/slot and failure-domain mapping, current synchronization/metric evidence. Clear management shell variables and helper as shown in Chapter 05 after inspection.
- Controlled HA change (separate approval and execution): synthetic acknowledgment journal, application recovery, data reconciliation, replica restoration and owner sign-off.

Do not mark live inspection or failure test complete based on offline output. Mark deferred items explicitly and attach actual evidence when performed.

------------------------------------------------------------------------

## 73. Key Takeaways

1.  Replication provides redundant shard copies for high availability.
2.  A primary is the active shard role, not a permanent node identity.
3.  Replicas must be monitored as actively as primaries.
4.  Replication is not backup.
5.  Default local replication is asynchronous; offset gaps, sync and ACK evidence have different meanings.
6.  High availability does not automatically guarantee zero data loss.
7.  Availability and durability are different engineering objectives.
8.  Primary and replica placement must reflect real failure domains.
9.  Synchronization and recovery consume capacity.
10. Failover includes clients, routing, role changes, and redundancy
    restoration.
11. Retry storms can make failover recovery worse.
12. An application can be healthy while Redis redundancy remains
    degraded.
13. Service recovery and full protection recovery must be tracked separately; maintain an owned degraded-HA incident/risk until protection is restored.
14. Replication, persistence, and backup solve different failure
    problems.
15. RPO and RTO must be documented, architected, and tested for each fault model; WAIT/WAITAOF are acknowledgment controls, not strong consistency.

------------------------------------------------------------------------

## 74. References

Official documentation (reviewed 2026-12-22; verify installed release and database engine):

- [Database replication and backlog](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Consistency during replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/consistency/)
- [Configure high availability for replica shards](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Configure database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
- [Durability and high availability overview](https://redis.io/docs/latest/operate/rs/databases/durability-ha/)
- [Redis OSS replication (engine concepts)](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [WAIT command](https://redis.io/docs/latest/commands/wait/)
- [WAITAOF command](https://redis.io/docs/latest/commands/waitaof/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
- [rladmin failover (planned promotion)](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/failover/)
- [Shard REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/shard/)
- [Database REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Shard statistics requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/stats/)
- [Prometheus v1-to-v2 metrics mapping](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v1-to-v2/)
- [Monitoring with metrics and alerts](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Schedule periodic backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Import data](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Shard failover REST requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/actions/failover/)
- [Database REST requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
- [Shard REST requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/)
- [WAIT considerations FAQ](https://redis.io/faq/doc/1od27s187h/considerations-about-the-wait-command-in-redis-enterprise)
- [Quorum-only nodes](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/)
- [Maintenance mode for cluster nodes](https://redis.io/docs/latest/operate/rs/clusters/maintenance-mode/)

The offline model and static review do not prove live role transition, durability, failover timing, synchronization, client compatibility or replica placement.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 09 --- Redis Enterprise Administration Interfaces: UI, rladmin & REST API](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md)**

Chapter 09 will cover:

-   Cluster Manager UI
-   `rladmin`
-   REST API
-   read vs change operations
-   authentication
-   secure credential handling
-   cluster inspection
-   database inspection
-   node/shard/proxy inspection
-   operational automation
-   API failure handling
-   auditability
-   hands-on administration lab
-   production administration runbooks
