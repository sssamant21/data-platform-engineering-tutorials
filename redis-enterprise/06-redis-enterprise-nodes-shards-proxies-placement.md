# Chapter 06 — Redis Enterprise Nodes, Shards, Proxies & Placement

[← Previous · 05](05-redis-enterprise-databases-endpoints-configuration.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 07 →](07-hash-slots-key-distribution-sharding-internals.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Administration\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers\
**Lab type:** Topology inspection, shard/proxy placement mapping,
capacity analysis, failure-domain review, safe failure simulation,
troubleshooting, and production acceptance

------------------------------------------------------------------------

## 1. Objective

A Redis Enterprise database is distributed across cluster
infrastructure.

To operate Redis Enterprise safely, an SRE or DBRE must be able to
answer:

``` text
Which nodes host this database?
Where are its primary shards?
Where are its replicas?
Are primary and replica copies separated appropriately?
Where are proxies running?
Is one node carrying significantly more workload?
Is one shard much hotter than the others?
What happens if a node fails?
Does the cluster have enough spare capacity to recover?
```

This chapter builds the topology model required to answer those
questions.

**Validation scope (2026-12-22):** Static documentation review for self-managed Redis Software, standard non-Active-Active databases. The examples describe normal stable topology; verify platform and engine releases, actual placement, database mode, quorum and permissions. Labs use read-only inspection and offline synthetic data; failures and maintenance are tabletop exercises. No live Redis Software cluster was used. Cloud, Kubernetes, Flex/Auto Tiering and Active-Active have deployment-specific behavior.

By the end, you should be able to:

-   Explain Redis Enterprise node architecture.
-   Explain the difference between cluster nodes and database shards.
-   Explain primary and replica shards.
-   Explain the proxy/routing layer.
-   Map a database to physical nodes.
-   Inspect shard placement.
-   Inspect proxy placement.
-   Understand placement constraints and failure domains.
-   Understand rack/zone awareness conceptually.
-   Calculate basic shard density.
-   Identify node and shard imbalance.
-   Distinguish capacity imbalance from workload skew.
-   Understand why cluster spare capacity matters during failure.
-   Analyze node-loss scenarios.
-   Build a production topology map.
-   Troubleshoot node, shard, replica, and proxy problems.
-   Perform a placement-readiness review.

------------------------------------------------------------------------

# Part 1 --- Redis Enterprise Node Architecture

## 2. Cluster Nodes

A Redis Software cluster contains one or more nodes; a single-node deployment is suitable for limited training but cannot provide ordinary intra-cluster replica HA.

Conceptually:

``` text
Redis Enterprise Cluster
|
+-- Node 1
+-- Node 2
+-- Node 3
+-- Node 4
```

A node contributes resources such as:

``` text
CPU
memory
network
storage
```

to the cluster.

Database components are placed across these nodes.


A production cluster is generally recommended to have an odd number of nodes, at least three. The management control plane uses **node-based majority quorum**, independent of primary/replica data placement. With N voting members, a majority requires floor(N/2)+1 reachable members: 3 nodes need 2, 4 need 3, and 5 need 3. This simplified calculation assumes all configured members take part; verify actual membership/reachability and supported topology. A surviving shard/replica without cluster quorum does not guarantee database recovery. A quorum-only node can contribute to the control plane without hosting data shards; do not count it as a spare data destination.

------------------------------------------------------------------------

## 3. Nodes Are Shared Infrastructure

A node may participate in multiple databases.

Example:

``` text
Node 1
|
+-- DB-A Primary Shard 1
+-- DB-B Replica Shard 2
+-- DB-C Primary Shard 1
+-- Node proxy and platform services
```

Therefore, troubleshooting a node requires understanding all workloads
placed on it.

A node can appear healthy at the OS level while one database shard is
overloaded.

Likewise, a database can appear healthy overall while one node is under
pressure.


The node hosts cluster services, shard processes and a multithreaded proxy. Cluster primary/secondary roles shown for nodes concern management coordination, not the master/slave role of an individual database shard. A secondary cluster node can host primary database shards. Monitor platform processes, proxy threads and shard main-thread CPU separately.

------------------------------------------------------------------------

# Part 2 --- Database Shards

## 4. What Is a Shard?

A shard holds a portion of a database's keyspace.

Example:

``` text
Database
|
+-- Primary Shard 1
+-- Primary Shard 2
+-- Primary Shard 3
+-- Primary Shard 4
```

The database's keys are distributed among the primary shards.

Sharding allows a database to use multiple execution resources and
distribute dataset capacity.


Each primary shard owns a subset of hash slots under the database's hashing policy. Its corresponding replica carries the same partition, not additional unique data capacity. An unsharded database has one primary. The BDB API shards_count is the number of primary shards, whereas node shard counts include primary and replica processes and potentially several databases. A four-primary replicated example normally has eight shard processes. This example is not an instruction to create eight shards under a trial license: check RAM/flash shard quotas, current usage and node limits.

------------------------------------------------------------------------

## 5. Primary Shard

A primary shard serves the authoritative active copy for its portion of
the database workload.

Conceptually:

``` text
Key A -> Primary Shard 1
Key B -> Primary Shard 2
Key C -> Primary Shard 3
```

The application normally does not select a shard directly.

Redis Enterprise routes requests appropriately.


The primary accepts the normal read/write workload for its slot range. One key is processed by one primary; adding primaries does not divide a single hot key into multiple independently processed keys. With OSS Cluster API disabled, the proxy routes client traffic; with it enabled, a cluster-aware client discovers supported endpoint/slot assignments. Avoid direct internal shard addresses.

------------------------------------------------------------------------

## 6. Replica Shard

When database replication is enabled, a primary shard has a replica
copy.

Example:

``` text
Primary Shard 1
       |
       v
Replica Shard 1
```

For a four-primary database:

``` text
Database
|
+-- Primary 1 -> Replica 1
+-- Primary 2 -> Replica 2
+-- Primary 3 -> Replica 3
+-- Primary 4 -> Replica 4
```

Replication increases availability but also consumes capacity.


Standard intra-cluster database replication is asynchronous and normally creates one replica for each primary. Replicas support failover, not an automatic read-scaling tier. Acknowledged writes can be lost during certain failure scenarios; replication does not replace backups or tested RPO/RTO. Budget approximately twice the dataset footprint with one replica before additional overhead, as discussed in [Chapter 05, Section 18](05-redis-enterprise-databases-endpoints-configuration.md#18-database-memory-is-explicitly-managed).

------------------------------------------------------------------------

# Part 3 --- Placement

## 7. Physical Placement

Shards run on cluster nodes.

Example:

``` text
Node 1
  Primary 1
  Replica 3

Node 2
  Primary 2
  Replica 4

Node 3
  Primary 3
  Replica 1

Node 4
  Primary 4
  Replica 2
```

The physical map matters during:

``` text
node failure
maintenance
capacity planning
performance troubleshooting
rebalancing
```


Placement is managed by Redis Software. Dense policy packs database shards onto fewer eligible nodes; sparse spreads them across more nodes. Dense is the cluster default for new databases unless changed. Current guidance favors dense for RAM-only standard proxy databases and sparse for OSS Cluster API or Auto Tiering workloads; validate the setting against your release and actual workload. Neither policy supersedes primary/replica separation, memory reservation, storage eligibility and rack-zone constraints. License counts, shard limits, and eligibility may constrain placement. Do not rebalance solely because counts differ.

------------------------------------------------------------------------

## 8. Primary and Replica Separation

In a standard replicated Redis Software database, the product places a primary and its corresponding replica on **different nodes**. Same-node placement below is a hypothetical unsafe comparison, not a supported intended topology:

``` text
Unsafe hypothetical: Node 1 holds P1 and its corresponding R1
Supported pair:      Node 1 holds P1; Node 2 holds R1
```

Different nodes are necessary but not sufficient for protection against rack, host, power, zone or regional loss. A simultaneous failure of nodes containing both copies can make a partition unavailable; copies may still be recoverable from durable storage but must not be presumed available. If inspection suggests same-node or missing pairs, verify database UID, assigned slots, timestamp, transition state and mapping before escalating; don't manually move shards to repair an apparent worksheet mismatch. Rack-zone awareness must be configured and verified for failure domains beyond the node.

------------------------------------------------------------------------

# Part 4 --- Failure Domains

## 9. What Is a Failure Domain?

A failure domain is infrastructure that can fail together.

Examples:

``` text
node
rack
power domain
availability zone
host group
```

If both primary and replica reside in the same failure domain,
replication may not protect against that domain's failure.


Several logical nodes on one physical host, rack, power circuit or zone can fail together. Failure-domain analysis must cover both control-plane majority and data-plane availability: at least one healthy copy of every required partition plus reachable endpoint/proxy, capacity and usable network. A two-zone 2+2 four-node example cannot keep a three-node majority after loss of either two-node zone even if each shard pair spans zones.

------------------------------------------------------------------------

## 10. Rack / Zone Awareness

Enable rack-zone awareness only using the release-supported cluster procedure, with verified rack IDs corresponding to real infrastructure failure domains. Redis Software uses rack-zone IDs to separate matching primary/replica shards and associated endpoints; it also constrains movement, recovery, and maintenance. Do not infer rack awareness from node names alone.

Illustrative five-node distribution across three independent zones: A has 2, B has 2, C has 1. Majority is 3; loss of any one zone leaves at least 3 members. Every required shard pair and endpoint must also span zones and the surviving nodes must have placement capacity. This arithmetic is necessary but not sufficient: loss of a zone can leave no eligible destination in a different domain for some recreated replica. Verify actual quorum, host mapping, storage type, rack-zone settings and replica HA. The two-AZ/two-copies pattern by itself does not guarantee zone-level availability.

Do not change rack IDs, enable rack awareness, or move shards during the lab. Plan architecture transitions with platform owner and release-specific documentation.

------------------------------------------------------------------------

# Part 5 --- Proxy Architecture

## 11. Proxy Role

The Redis Enterprise proxy/routing layer helps route client requests
from the database endpoint to the appropriate shard.

Simplified:

``` text
Client
  |
  v
Database Endpoint
  |
  v
Proxy
  |
  +----> Shard 1
  +----> Shard 2
  +----> Shard 3
```

The proxy provides abstraction between clients and physical shard
placement.


Redis Software normally runs one multithreaded proxy process on each node. The database's endpoint proxy policy determines which proxies are active/bound (single, all primary-shard nodes, or all nodes). An active endpoint need not be colocated with a primary. More bindings can reduce cross-node hops and distribute traffic but add connections and resource load. Check endpoint policy and actual bound listeners rather than counting every proxy process as an active endpoint.

Before converting a node to [quorum-only service](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/), check **every database** for the all-nodes proxy policy. A single database using that policy binds an endpoint on every node and blocks conversion even if the candidate hosts no shards. Verify both shard and endpoint inventory before planning a change.

------------------------------------------------------------------------

## 12. Why Clients Should Not Track Shard Locations

Shard placement can change because of:

``` text
node failure
maintenance
rebalancing
resharding
cluster changes
```

Applications should use the supported database connectivity model rather
than hard-coding internal shard locations.


In normal proxy mode use the supported FQDN/port and certificate identity; in OSS Cluster API mode use a supported cluster-aware client, reachable advertised endpoints and TLS identity checks for connections and redirects. Follow approved DNS/reconnect behavior and bounded retry policy; failover can interrupt existing connections. Cluster manager UI/API uses a separate identity and endpoint.

------------------------------------------------------------------------

# Part 6 --- Topology Inspection

## 13. Start With Cluster Status

On an authorized self-managed Redis Software node, read the current cluster snapshot:

``` bash
rladmin status
```

Record timestamp, cluster identity, roles/node health, database statuses, endpoint bindings and shard states. The node ROLE column is the management-plane role; shard ROLE is the data-plane role. Verify that cluster quorum and database redundancy are healthy; an OK status is not an end-to-end application SLO check. For output scope and available options consult the deployed release reference.

------------------------------------------------------------------------

## 14. Inspect Nodes

Use the documented status and configuration commands:

``` bash
rladmin status nodes
rladmin info node
```

Status includes node IDs, addresses, roles, shard counts, cores, free/provisional RAM, rack metadata where applicable and status. The info command shows node configuration; it is not a CPU or memory time series. Use current platform monitoring for utilization. Identify quorum-only or maintenance nodes and node shard limits before modeling eligible destinations.

------------------------------------------------------------------------

## 15. Inspect Databases

Use status to read identity, configuration summary and endpoints:

``` bash
rladmin status databases
```

For one confirmed database UID, the documented command is illustrated below; replace 17 with the target UID already verified against cluster identity:
``` text
rladmin info db db:17
```
Record name, UID, primary count, replica configuration, placement policy, endpoint status and quota. Use UI and approved API projection where status/info lacks fields. Never infer configured replica HA solely from replica rows.

------------------------------------------------------------------------

## 16. Inspect Shards

Use the supported status subcommand rather than the unsupported rladmin info shard:

``` bash
rladmin status shards
```

For a confirmed target database (illustrative UID 17):
``` text
rladmin status shards db db:17
```
Map database ID, shard ID, node, role, slots, used memory and status. The legacy master/slave terms in output mean primary/replica shard. Pair by database ID and stable assigned slot partition, not numeric shard ID or list order. Compare with current synchronization/placement and avoid interpreting a transient reshard or failover snapshot as steady state.

------------------------------------------------------------------------

## 17. Inspect Proxies

Read proxy configuration and actual endpoint bindings separately:

``` bash
rladmin info proxy all
rladmin status endpoints
```

Proxy ID identifies its node; correlate endpoint table database UID, endpoint role, node, listener and status. A proxy process may be passive for this database. Review per-proxy connections, CPU/threads, network, TLS and application latency metrics before a conclusion.

------------------------------------------------------------------------

# Part 7 --- REST API Inspection

## 18. Read-Only API Workflow

Use the approved, TLS-verified read-only management helper from [Chapter 05, Section 54](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety). It permits only documented GET resources, prompts for the separate management password, checks HTTP status, validates a selected database UID and projects only approved scalar fields. Confirm test cluster identity and role before use; it is not appropriate to reuse data-plane credentials. Raw database/cluster JSON may include credentials. No configuration or management action calls are needed.

The relevant resources are GET /v1/nodes, /v1/bdbs/{uid}, /v1/shards and /v1/proxies; the /v1/shards projection filters by the target BDB UID. Cluster-wide inventory requires the appropriate read role. Missing or stale fields are unknown; compare results with GUI/status and timestamp before making a placement decision.

------------------------------------------------------------------------

## 19. Nodes

With the Chapter 05 helper set up in the approved test management session:

``` bash
api_inspect nodes
```

The projection uses node UID, name, status and shard_count if exposed. Map to the node status rack/provisional RAM tables and platform monitoring. The count is total shard processes, not database-specific or primary-only. Do not log raw topology or hidden fields.

------------------------------------------------------------------------

## 20. Shards

For the confirmed target database UID:

``` bash
api_inspect shards
```

The filtered projection includes shard UID, bdb_uid, node_uid, role, assigned_slots, status, detailed_status and report_timestamp. Validate grouping and freshness; master/slave are primary/replica. New, missing or trimming slots during redistribution require investigation rather than automated corrective actions. For synchronization details use the documented UI/API/metrics under approval.

------------------------------------------------------------------------

## 21. Proxies

Inspect the projected proxy configuration:

``` bash
api_inspect proxies
```

Join proxy UID to the node inventory. The proxy API result alone does not establish a database endpoint binding or utilization. Use the endpoint status table and monitored connections/thread usage to establish the path; validate field availability from release documentation.

------------------------------------------------------------------------

# Part 8 --- Build a Topology Map

## 22. Example

Suppose:

``` text
Database: catalog-cache
Primary shards: 4
Replication: enabled
Cluster nodes: 4
```

Observed:

``` text
Node 1
  Primary 1
  Replica 3

Node 2
  Primary 2
  Replica 4

Node 3
  Primary 3
  Replica 1

Node 4
  Primary 4
  Replica 2
```

Draw:

``` text
P1 Node1 ---- R1 Node3
P2 Node2 ---- R2 Node4
P3 Node3 ---- R3 Node1
P4 Node4 ---- R4 Node2
```

This immediately exposes the failure relationships.


This is an illustrative four-data-node map, not a recommendation to deploy an even-sized cluster. Assuming four voting nodes, three must remain reachable for quorum. Assign failure domains and identify endpoint bindings separately. With one replica per primary, there are 8 shard processes. If Node 2 disappears, P2 may promote its R2 on Node 4 and P4 loses R4; both partitions then have one surviving copy each. Check quorum, synchronization, proxy failover, capacity and eventual replica recreation before declaring recovery.

------------------------------------------------------------------------

# Part 9 --- Shard Density

## 23. What Is Shard Density?

Shard density is the number of shard processes/components placed on a
node.

Simple count:

``` text
Node 1 = 8 shards
Node 2 = 8 shards
Node 3 = 8 shards
Node 4 = 8 shards
```

This appears balanced by count.

But count alone is not enough.


Report cluster-wide node totals separately from target-database counts (primary, replica, total). The status SHARDS column can show count/limit; node `PROVISIONAL_RAM` reflects placement capacity, not simply physical free RAM. A zero shard count can be intentional for a quorum-only node. Dense placement can be valid; sparse can spread traffic at extra hops. Check licensed RAM/flash shard limits and node maximum shard/listener capacity.

------------------------------------------------------------------------

## 24. Equal Shard Count Does Not Mean Equal Load

Example:

``` text
Node 1:
8 shards
CPU 85%

Node 2:
8 shards
CPU 30%
```

Potential reasons:

``` text
hot shard
hot key
different databases
different command rates
larger datasets
background work
network load
persistence activity
```

Balance must be evaluated by workload and resources, not only shard
count.


Compare same observation window, CPU denominator (host capacity vs shard main thread), role, shard dataset/size, operations/s, response bytes, client latency and background activity. A normalized busy main thread can saturate while aggregate host CPU is low on many cores. Use node and per-process metrics, not a mean alone.

------------------------------------------------------------------------

# Part 10 --- Shard-Level Workload

## 25. Database Average Can Hide Skew

Suppose four primary shards:

``` text
Shard 1 CPU = 95%
Shard 2 CPU = 25%
Shard 3 CPU = 20%
Shard 4 CPU = 20%
```

Average:

``` text
40%
```

Database average looks comfortable.

Shard 1 is saturated.

This is why shard-level observability matters.


The arithmetic mean is (95 + 25 + 20 + 20)/4 = 40% of the per-shard CPU unit for this synthetic example. It is not equivalent to node CPU or necessarily the dashboard's database metric. Check maximum and distribution, per-primary main-thread utilization, p95/p99/errors and sustained load; 95% may indicate saturation only when interpreted with its actual metric and workload latency.

------------------------------------------------------------------------

## 26. Common Causes of Shard Skew

Potential causes:

``` text
hot key
uneven key distribution
large expensive key
uneven request pattern
application partitioning
different command complexity
```

Do not automatically add nodes.

First determine whether workload can actually distribute.


Separate count skew (uneven keys), size skew (bytes), and access/command skew (ops, CPU, response sizes). Hash tags colocate keys and can create hot partitions. Equal key counts do not imply equal load. Use bounded diagnostics and existing metrics; do not run full collection reads, KEYS *, broad scans or arbitrary DEBUG/MONITOR on an incident cluster.

------------------------------------------------------------------------

# Part 11 --- Node Capacity

## 27. Capacity Dimensions

A Redis Enterprise node has several relevant capacity dimensions:

``` text
CPU
RAM
network
storage
I/O
shard density
```

The bottleneck may differ by workload.


Assess database quota, reserved capacity per node, minimum node resources, licensed shard type/limit, node shard/listener limits, persistence/flash free space and failure-domain eligibility. Cluster-wide free capacity is not sufficient if no eligible node can host a specific shard; model placement and recovery independently.

------------------------------------------------------------------------

## 28. CPU Capacity

Redis workloads can become CPU constrained because of:

``` text
high command rate
expensive commands
large responses
hot keys
many shards
TLS overhead
background operations
```

One node can be CPU constrained while cluster average remains moderate.


Redis command execution on a shard is predominantly single-main-thread for typical core commands; I/O, background work, modules and proxy threads can use other cores. Adding vCPU or nodes may not resolve saturation of a single shard main thread. Distinguish CPU percent of one thread from percent of total host or allocated cores; track steal/container limits where relevant.

------------------------------------------------------------------------

## 29. Memory Capacity

Node memory must support placed database components and operational
headroom.

Consider:

``` text
primary data
replicas
platform overhead
fragmentation
failover
resharding
temporary movement
```

A cluster that is nearly full may have difficulty recovering gracefully
from a node failure.


Redis Software database quota includes primary and replica footprints, while node free RAM/RSS, fragmentation, reserved memory, replication buffers, persistence copy-on-write, and platform processes are separate considerations. `rladmin status nodes` distinguishes OS FREE_RAM, provisioning PROVISIONAL_RAM and overbooking depth. A quorum-only/maintenance node or node at shard limit may expose zero provisioning capacity even when OS RAM is free. For Auto Tiering, budget RAM and flash, I/O and shard type. Do not double-count replicated usage.

------------------------------------------------------------------------

## 30. Network Capacity

Redis can generate significant network traffic through:

``` text
client responses
replication
resharding
backup
recovery
large values
cross-node routing
```

Large values can create network pressure even when command rate is
modest.


Capacity must also support recovery traffic and client redirection/reconnection. Check bandwidth, utilization, packets/errors/drops, proxy connections and replication synchronization; use a bounded peak/failure window and distinguish rates (bytes/s vs counters). Test network and disk budgets for resharding and replica rebuild in addition to steady state.

------------------------------------------------------------------------

# Part 12 --- Spare Capacity

## 31. Why Spare Capacity Matters

Healthy normal-state utilization is not the only requirement.

The cluster must tolerate:

``` text
node loss
maintenance
shard movement
replica recreation
traffic growth
```

Example:

``` text
4 nodes
each at 90% capacity
```

may look efficient.

But after one node fails, remaining nodes may not have enough capacity
to absorb recovery workload safely.


At uniform 90% utilization on four equally sized data nodes of capacity C, workload requiring 3.6C cannot fit in three surviving nodes (3C) if the original resource demand must be restored; 120% aggregate required before rebuild overhead. This is an illustrative conserved-capacity model, not a prediction of observed post-failure usage (failed replicas temporarily reduce physical use). CPU, RAM, disk and network differ; consider demand shifts after promotion and replica recreation.

------------------------------------------------------------------------

## 32. N+1 Thinking

N+1 is a capacity/failure scenario, not just a node-count target. For equal eligible data nodes, a simplified headroom bound is:

``` text
N active data nodes, each usable capacity C
Measured peak demand D including desired replica restoration
One node lost: available capacity = (N - 1) × C
Require D + rebuild/headroom allowance <= (N - 1) × C

Example: 4 nodes × 64 GiB usable shard capacity = 256 GiB
Measured/forecast peak demand for primary + replica data accounting = 160 GiB
One lost: 192 GiB usable across survivors
Assume 16 GiB additional recovery budget: 176 / 192 = 91.7%
Residual = 16 GiB before any additional unmodeled overhead
```

The numbers are illustrative, not a vendor-prescribed threshold. "Usable capacity" here is after other reserved node overhead and must not count the same bytes twice. A conservative target might require substantially more headroom. The 176 GiB model is only a necessary aggregate check: next verify each lost shard can be placed on an eligible node in another failure domain, with shard/listener limits, license, CPU, disk and network budget. Exclude quorum-only or maintenance nodes from eligible data capacity. Control-plane majority is a separate check. For zone loss, remove the entire relevant domain, not just one node.

------------------------------------------------------------------------

# Part 13 --- Node Failure

## 33. Failure Sequence

Illustrative standard replicated database node-loss sequence:

``` text
Failure detected -> check control-plane quorum
  -> eligible synchronized replica can promote if primary lost
  -> endpoint bindings/routing adjusted as needed
  -> clients reconnect/observe write ambiguity
  -> serving data may now have reduced redundancy
  -> replica HA may provision/synchronize a new replica
  -> verify restored redundancy, placement and SLO
```

Actual behavior depends on cluster majority, replication, failure detection, replica eligibility/sync, endpoint policy and client behavior. Losing both copies of a partition or losing quorum may require formal recovery rather than ordinary failover. Asynchronous replication permits data loss; no zero-downtime or zero-RPO promise. Check whether the service responds, whether required data is intact, and whether protection has returned as distinct gates.

------------------------------------------------------------------------

## 34. After Failover, HA May Be Degraded

Suppose:

``` text
Primary P1 -> Node 1
Replica R1 -> Node 3
```

Node 1 fails.

The replica may become the active copy according to HA behavior.

But until redundancy is restored, that shard may temporarily have
reduced protection.

Operational work is not complete merely because the application
recovered.


Automatic replica recreation on another eligible node depends on replica HA being enabled at both cluster and database level, rack/placement, capacity, and grace/cooldown periods. Current standard self-managed documentation describes default 10-minute grace, one-hour cluster cooldown and two-hour database cooldown; these are configuration defaults, not deadlines or guaranteed restoration. Verify actual release/configuration with `rladmin info cluster` and the target database settings. Check alerts and synchronization; never reduce grace/cooldown or trigger extra failovers to force a recovery without an approved procedure.

------------------------------------------------------------------------

# Part 14 --- Maintenance

## 35. Planned Node Maintenance

Before taking a node out of service, understand:

``` text
which primaries are on it
which replicas are on it
which proxies are on it
which databases are affected
available capacity elsewhere
current cluster health
current redundancy
```

Do not begin maintenance from only:

``` text
node CPU looks low
```


Use maintenance mode according to the exact version's documented procedure and organizational change controls. It prevents new shard/endpoint placement on the target node and migrates existing components where capacity permits. Activation success alone is not permission to take the server offline: verify all required shards and endpoints have moved, redundancy and majority remain available. If a node is permanently quorum-only, do not reset it as though it were a temporary maintenance node.

------------------------------------------------------------------------

## 36. Maintenance Precheck

Capture:

``` text
cluster status
node status
database status
shard placement
replica health
proxy health
memory headroom
CPU headroom
alerts
active incidents
```

If the cluster is already degraded, routine maintenance may increase
risk.


Map remaining actual voting membership after all current and proposed offline nodes, not just the current command's precheck. Document any already-degraded replica, pending action, reshard, synchronization, backup/maintenance conflict, licensing, rack placement and provisioning headroom. Stop routine maintenance if any required gate is unknown/unhealthy; one node at a time unless an explicitly validated plan permits more. Never take a majority offline together.

------------------------------------------------------------------------

# Hands-On Lab --- Topology Mapping

## 37. Lab Goal

You will:

1.  inspect cluster status
2.  list nodes
3.  identify target database
4.  list shards
5.  identify primary shards
6.  identify replicas
7.  map shards to nodes
8.  list proxies
9.  map proxies to nodes
10. record node capacity
11. calculate shard density
12. compare shard workload
13. review failure-domain placement
14. simulate node-loss impact on paper
15. create a maintenance precheck
16. create a topology diagram

No destructive node operation is required.


Use an authorized **test** Redis Software cluster and one identified standard replicated training database for read-only status/configuration, TLS-verified REST and metrics. If you have no cluster or license, complete the synthetic jq exercise and tabletop examples; mark live inspections skipped. Four-primary examples are synthetic; the trial may permit only four total shard processes including replicas. No node restart, failover, migration, maintenance-mode change, routing change, or writes are permitted in this lab. Use Bash, approved rladmin access on a cluster node, and jq/curl for API/offline analysis; never obtain higher privileges just to finish the lab.

------------------------------------------------------------------------

## 38. Lab 1 --- Cluster Status

Only in the authorized test management session:

``` bash
rladmin status
```

Record exact cluster identity, timestamp and platform version, total voting nodes and reachable members, database count, role/status, endpoint bindings, and shard counts. Determine whether the observed snapshot is stable. If quorum or redundancy is degraded or a topology change is in progress, do not continue with change scenarios; record findings and keep the exercise read-only.

------------------------------------------------------------------------

## 39. Lab 2 --- Node Inventory

Inspect node status and configuration:

``` bash
rladmin status nodes
rladmin info node
```

Use the UI/infrastructure inventory for real failure-domain mapping; do not infer physical location from hostname. Complete:

| Node UID | Mgmt role/status | Rack/zone | Data eligible? | Shards/limit | Free/provisional RAM |
|---|---|---|---|---|---|
| | | | | | |

Record quorum-only/maintenance nodes explicitly and pair configuration with measured resource data. Store only authorized topology evidence.

------------------------------------------------------------------------

## 40. Lab 3 --- Database Inventory

Choose one authorized standard replicated test database. First identify it from the status table:

``` bash
rladmin status databases
```

Compare name, cluster and endpoint with UI. Enter its previously confirmed numeric UID:

``` bash
read -r -p "Confirmed test database UID: " DB_UID
if [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info db "db:$DB_UID"
else
  echo "Invalid database UID; stop" >&2
fi
```

If UID is invalid/mismatched, stop. Record name, UID, engine, primary count, replication/replica HA, quota bytes, placement and proxy policy, endpoint mode and health. Do not expose secret-bearing raw configuration.

------------------------------------------------------------------------

## 41. Lab 4 --- Shard Inventory

List only the verified database's shard rows using the documented status filter:

``` bash
if [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status shards db "db:$DB_UID"
else
  echo "Invalid database UID; stop" >&2
fi
```

Build a timestamped stable-topology worksheet:

| Database UID | Shard UID | Primary/replica | Node UID | Assigned slots | Status / sync evidence |
|---|---|---|---|---|---|
| | | | | | |

Role labels in status may use master/slave. Slot range, not matching numeric UID, associates corresponding copies when topology is stable. Use API and/or UI confirmation in case of ambiguous rows.

------------------------------------------------------------------------

## 42. Lab 5 Pair Primaries and Replicas

Match primary and replica by database UID and assigned-slot partition in a stable topology. The normal objective for a replicated partition is one primary and one replica on separate nodes, both healthy and replica synchronized. During resharding/failover, slot labels or roles may change; do not infer pairing from row order, stale reports, or shard ID similarity.

The following **offline** Bash/jq exercise analyzes sanitized rows shaped like the Chapter 05 shard projection. It connects to no cluster. Input must contain only one standard replicated database with recognized legacy role labels and nonempty, consistent assigned-slot strings; it groups identical slot strings, not parsed normalized interval sets. It rejects empty input, malformed rows, duplicate shard IDs and multiple database UIDs. Candidate pair means only reported role/count/separation/state observed in the input; it does not prove sync, complete slot coverage, quorum, rack awareness or recovery readiness.


``` bash
topology_summary() {
  jq -e '
    def idok:
      (type == "string" or type == "number") and (tostring|test("^[1-9][0-9]*$"));
    if type != "array" or length == 0 then error("empty or invalid shard array")
    elif any(.[]; type != "object") then error("invalid row type")
    elif any(.[]; ((.uid|idok) and (.bdb_uid|idok) and (.node_uid|idok)
          and (.assigned_slots|type == "string" and length > 0)
          and (.role == "master" or .role == "slave")) | not)
      then error("missing identity, slots or unsupported role")
    elif (map(.uid|tostring)|unique|length) != length
      then error("duplicate shard UID")
    elif (map(.bdb_uid|tostring)|unique|length) != 1
      then error("expected exactly one database UID")
    else
      {
        pairs: (group_by(.assigned_slots) | map(
          . as $rows |
          ($rows|map(select(.role=="master"))) as $p |
          ($rows|map(select(.role=="slave"))) as $r |
          {slots:$rows[0].assigned_slots,
           primaries:($p|map({uid,node_uid})),
           replicas:($r|map({uid,node_uid})),
           assessment:
             (if ($p|length)!=1 or ($r|length)!=1 then "review-copy-count"
              elif ($p[0].node_uid|tostring)==($r[0].node_uid|tostring)
                then "review-same-node"
              elif any($rows[]; .status!="active" or .detailed_status!="ok")
                then "review-reported-status"
              else "candidate-pair" end)}
        )),
        target_database_density: (group_by(.node_uid|tostring) | map(
          {node_uid:.[0].node_uid,
           primaries:map(select(.role=="master"))|length,
           replicas:map(select(.role=="slave"))|length,
           total:length}
        ))
      }
    end'
}
```


Use this fabricated example; identifiers are deliberately not a real environment. It represents two primaries, two replicas and three data nodes:

``` bash
topology_summary <<'JSON'
[
  {"uid":"11","bdb_uid":17,"node_uid":"1","role":"master","assigned_slots":"0-8191","status":"active","detailed_status":"ok"},
  {"uid":"12","bdb_uid":17,"node_uid":"2","role":"slave","assigned_slots":"0-8191","status":"active","detailed_status":"ok"},
  {"uid":"13","bdb_uid":17,"node_uid":"3","role":"master","assigned_slots":"8192-16383","status":"active","detailed_status":"ok"},
  {"uid":"14","bdb_uid":17,"node_uid":"1","role":"slave","assigned_slots":"8192-16383","status":"active","detailed_status":"ok"}
]
JSON
```

Expected: two candidate pairs and density Node 1 = 2, Node 2 = 1, Node 3 = 1. Change only the synthetic JSON to model a missing replica (remove row 12), same-node representation (row 12 node_uid 1) or unhealthy state (row 12 detailed_status down); expect respective review labels. Invalid rows should fail rather than report a healthy map. These are indicators for operator review, never authorization to move or delete a shard. The live optional exercise is in Section 50.

------------------------------------------------------------------------

## 43. Lab 6 --- Failure-Domain Review

Join the stable pair map to verified physical rack/zone metadata:

| Slot partition | Primary domain | Replica domain | Assessment | Evidence |
|---|---|---|---|---|
| | | | separate / same / unknown | |

Same domain or unknown domain is a risk requiring review; it is not permission to change rack IDs or move shards. Also remove each failure domain from the actual voting membership and verify the remaining majority; confirm the surviving copy, endpoint reachability, eligible placement capacity and replica HA. Document unsupported domain-loss scenarios as design gaps.

------------------------------------------------------------------------

## 44. Lab 7 --- Proxy Inventory

Map proxy/node identity separately from active endpoint bindings:

``` bash
rladmin info proxy all
rladmin status endpoints
```

Record:

| Database UID | Endpoint binding / listener role | Proxy node | Status | Policy / evidence |
|---|---|---|---|---|
| | | | | |

Actual proxy thread utilization and connections are monitoring measures, not inferred from number of active listeners. Do not count a passive proxy as an active path.

------------------------------------------------------------------------

## 45. Lab 8 --- Node Shard Density

Count **all cluster** primary and replica shard processes per node using the status node table; record configured limits. Separately count the target database's shard processes from the slot map (or the offline summary in Section 42). Example cluster-wide counts:

| Node | Primary processes | Replica processes | Total |
|---|---:|---:|---:|
| Node 1 | 4 | 4 | 8 |
| Node 2 | 3 | 5 | 8 |
| Node 3 | 5 | 3 | 8 |

Totals count 12 primaries, 12 replicas and 24 processes, across potentially several databases. This is not a target layout recommendation. Equal count does not imply equal load or available capacity. Quorum-only nodes can correctly have zero; record eligibility and licensed shard-type consumption.

------------------------------------------------------------------------

## 46. Lab 9 --- Add Resource Context

Using approved monitoring over the same time window, collect current and peak dimensions; do not mix CPU denominators or database quota with host usage.

| Node | Shards / limit | CPU peak (unit) | RAM/RSS / provisional RAM | Disk/flash headroom | Network peak / errors | Domain |
|---|---|---|---|---|---|---|
| | | | | | | |

Compare both sustained pressure and recovery window requirements. An apparently cool node may be ineligible for a shard because of rack, maintenance, shard limit, licensing, storage or reserved-memory constraints.

------------------------------------------------------------------------

## 47. Lab 10 --- Per-Shard Workload

Use shard-scoped metrics from the deployed monitoring version and documented metric definitions. Record consistent timestamps and roles:

| Shard UID | Role / node | Ops/s | Main-thread CPU % | Used memory bytes / quota | Network / response bytes | Status |
|---|---|---:|---:|---|---|---|
| | | | | | | |

Compare primaries with primaries for command workload, and replicas for sync/rebuild load. Separate resource use from application p95/p99 latency; no single metric proves a hot key. Use bounded read-only evidence and avoid broad diagnostics during peak traffic.

------------------------------------------------------------------------

## 48. Lab 11 --- Topology Diagram

Draw the data path plus distinct replication relationships. For the offline two-primary example in Section 42:

``` text
           Verified database endpoint(s)
                      |
             Active proxy binding(s)
               /                 \
     P1 Node 1 (0-8191)    P2 Node 3 (8192-16383)
          | replica sync         | replica sync
     R1 Node 2               R2 Node 1
```

Add confirmed failure domains, management-plane majority and eligible recovery destinations. Mark proxy bindings unknown unless observed; do not draw replicas as normal client-serving primaries. Record timestamp, database UID and mode, actual vs intended state, and criticality. Keep any real topology diagram restricted.

------------------------------------------------------------------------

# Part 15 --- REST API Lab

## 49. Nodes API

Optional live read-only portion: set up the [Chapter 05 API helper](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety) again in the approved test management session (it may have been unset at the end of Chapter 05). Confirm cluster and database identity before node inspection:

``` bash
api_inspect cluster
```

Only after confirming cluster identity, inspect the selected database and nodes:

``` bash
api_inspect databases &&
api_inspect database &&
api_inspect nodes
```

Cross-check the expected cluster name, database name/UID against the authorized target and node results against status/UI. Stop on identity mismatch, error, missing role or stale data; the helper cannot independently know which cluster was approved. No raw response or passwords should enter logs.

------------------------------------------------------------------------

## 50. Shards API

Inspect the standard replicated database shard projection only after verifying identity in Section 49. Reuse the offline function defined in Section 42 (in the same Bash session).

``` bash
(
  set -o pipefail
  api_inspect shards | topology_summary
)
```

The pipeline propagates API or parsing failures. A candidate pair is not full HA acceptance. Confirm actual timestamps, slot coverage under the deployed hashing policy, one valid primary per partition, replica synchronization, rack assignment, quorum and recovery capacity using the status/UI/metrics. For any review label, ambiguous slots or ongoing change, stop automated interpretation and investigate; no mutating action is triggered.

------------------------------------------------------------------------

## 51. Proxies API

Read the projected proxy configuration:

``` bash
api_inspect proxies
```

Cross-check proxy UID to node and endpoint binding in the worksheet. Missing fields require release-specific inspection, not assumed defaults. If unavailable, use the status/UI path instead. End the local lab session after recording only approved observations:

``` bash
unset API_HOST API_PORT API_CA API_USER DB_UID
unset -f api_inspect topology_summary 2>/dev/null || true
```

No credentials were saved by the helper; do not delete shared trust material. No remote configuration or data modification is required.

------------------------------------------------------------------------

# Failure Simulation

## 52. Failure 1 --- Node Loss Tabletop

**Tabletop only.** Do not shut down, isolate, or fail over any live node. Use the offline Section 42 map. Assume Node 1 disappears:

- 3 voting nodes become 2: majority is 2 if both surviving configured voters communicate.
- P1 on Node 1 is lost; surviving R1 on Node 2 may promote if eligible.
- P2 on Node 3 keeps serving if healthy; R2 on Node 1 is lost.
- Both partitions have only one surviving copy. If capacity, rack constraints, replica HA and cooldown permit, recreate replicas on different eligible nodes.
- If an endpoint was bound to Node 1, check surviving endpoint/proxy bindings and client reconnection. The synthetic map does not establish the endpoint path.

Map the failure conditions (available replica, quorum, expected application interruption, ambiguous writes, valid destination for each new replica) and recovery gates. Repeat only on paper for a complete zone loss and compare. Do not assume recovery succeeded merely because PING responds.

------------------------------------------------------------------------

## 53. Failure 2 --- Replica Placement Risk

Tabletop: P1 on Node 1 / AZ-A and R1 on Node 2 / AZ-A. Separation of nodes improves tolerance of one node failure when quorum, replica and endpoint are healthy; it does not preserve a live copy after loss of AZ-A. If a zone contains a majority, its loss can also remove control-plane quorum regardless of data placement. Record explicit conditions, actual zone distribution, expected surviving endpoints and backup/recovery path. No placement change is required.

------------------------------------------------------------------------

## 54. Failure 3 --- Hot Shard

Scenario:

``` text
P1 CPU 95%
P2 CPU 25%
P3 CPU 20%
P4 CPU 20%
```

Database average:

``` text
40%
```

Investigation order:

``` text
hot key
key distribution
command mix
large keys
application traffic partitioning
```

Do not begin with:

``` text
add nodes
```


The 40% arithmetic mean is only a synthetic mean of per-primary CPU. Investigate sustained main-thread CPU, command complexity, response bytes, per-slot key size/access skew and p99 errors/latency. Do not generate a hot workload or huge key on a live database for this exercise.

------------------------------------------------------------------------

## 55. Failure 4 --- Cluster Nearly Full

Tabletop: assume four equal eligible data nodes each with usable capacity C and reported demand 88%, 91%, 89%, 90% of C respectively. Restoring the original aggregate demand requires 3.58C; after a node outage only 3C remains, so the simplified restored-demand ratio is 3.58/3 = 119.3% before extra recovery overhead.

This necessary aggregate check fails if these are conserved memory demands, even before per-destination placement and quorum. The actual reported utilization metric must be understood (CPU, RAM, quota, provisioning or I/O are not interchangeable). Do not take Node 4 offline on this evidence; use authorized capacity expansion or scheduling after a validated plan. Do not keep replicas on an offline node as a routine workaround.

------------------------------------------------------------------------

## 56. Failure 5 --- Equal Shard Count, Unequal CPU

Scenario:

``` text
Node A = 8 shards, CPU 80%
Node B = 8 shards, CPU 30%
```

Possible explanations:

``` text
hot shards
different databases
different command rates
persistence/background work
network/TLS workload
```

Do not rebalance only by shard count.


Compare workload, resource ceilings and per-node role distribution; a count imbalance may be intentional. If moving the busy shard only relocates the bottleneck, redesign key distribution or reduce expensive work. Use approved mitigation, not automatic migration from a worksheet.

------------------------------------------------------------------------

# Troubleshooting

## 57. Node Down

Check:

``` text
cluster status
node status
affected shards
affected databases
primary/replica transitions
proxy health
remaining capacity
alerts
```

Then determine:

``` text
hardware/VM failure
network isolation
process/platform issue
maintenance event
resource exhaustion
```


Confirm reachable majority, distinguish lost management node role from primary shards, identify current endpoint routing and replica promotions, and determine whether data copies remain. If quorum loss or both copies missing, escalate to the approved cluster/database recovery runbook and vendor support; do not force cluster membership changes, reset nodes, or restart multiple nodes to test.

------------------------------------------------------------------------

## 58. Shard Down

Identify:

``` text
shard ID
database
role
node
replica pair
current database status
```

Then check:

``` text
node health
capacity
placement
replication state
recent failover
recent resharding
```


Match BDB UID and assigned slots; differentiate transient syncing/trimming/loading from persistent failure. Verify surviving copy, lag/sync status and client-visible impact. Do not force failover when the replica is not confirmed eligible/healthy. Do not kill internal migration or resharding.

------------------------------------------------------------------------

## 59. Replica Missing

Investigate:

``` text
replication enabled?
node failure?
insufficient capacity?
placement constraint?
recovery in progress?
recent maintenance?
```

A database can be serving traffic while redundancy is degraded.


Check replica HA at cluster and DB scope, grace/cooldown/priority, actual placement eligibility, reserved resources, rack IDs, license/shard limits and alerts. Escalate degraded redundancy and pause routine maintenance; don't disable replication or weaken separation to hide the alert.

------------------------------------------------------------------------

## 60. One Node High CPU

Break down:

``` text
which databases?
which shards?
which proxies?
which commands?
which hot keys?
background operations?
```

Cluster-wide average CPU is insufficient.


Correlate host CPU with shard main thread, proxy threads, persistence/fork work, platform services, network/TLS and workload metrics. Confirm units and peak windows. Do not assume cluster primary role creates all database CPU or rebalance a saturated shard blindly.

------------------------------------------------------------------------

## 61. One Node High Memory

Check:

``` text
shard placement
database sizes
replica placement
fragmentation
temporary migration
recovery
growth
```

Do not assume equal node count implies equal memory usage.


Compare OS free/RSS, quota and node provisioning RAM/overbooking depth; include replica footprint, tiering, fragmentation, buffers and persistence/recovery overhead separately. Identify one large/overused shard or a stranded capacity constraint. Do not force reclaim by killing processes or lowering quotas.

------------------------------------------------------------------------

## 62. Proxy Symptoms

Potential symptoms:

``` text
connection failures
increased latency
routing errors
client reconnects
partial endpoint impact
```

Investigate:

``` text
proxy status
node status
endpoint
network
TLS
database health
shard health
```


Compare `rladmin status endpoints` actual bindings and proxy policy, DNS/TCP/verified TLS from app network, proxy threads/connections/traffic, and database/shard state. OSS Cluster API clients may receive redirections, so validate advertised points and client retry/connection behavior. Do not hard-code internal shard IPs or bypass TLS.

------------------------------------------------------------------------

# Part 16 --- Placement Review

## 63. Placement Checklist

For each replicated production database:

``` text
Are primaries and replicas separated?
Are failure domains configured correctly?
Is one node overloaded with critical primaries?
Is one failure domain carrying too many copies?
Is spare capacity sufficient?
Are proxies healthy?
Are shard counts appropriate?
```


Also verify cluster majority remains after each protected failure, every slot has an eligible live copy and synchronized replica in the intended domain, active/passive endpoint paths, licensed and provisional capacity for recovery, and actual peak resource budgets; include explicit exclusions and unknowns.

------------------------------------------------------------------------

## 64. Critical Database Concentration

Suppose one node hosts primary shards from:

``` text
payments
sessions
authentication
patient-cache
```

Even if technically valid, losing that node can trigger simultaneous HA
activity across several critical services.

Placement review should consider correlated operational impact.


Control correlated failure across multiple services with ownership-approved placement and isolation. Consider both data shards and heavily used proxy endpoints, plus concurrent cache repopulation, replica migration and shared source load. Dense placement may concentrate one database yet be valid; evaluate aggregate failure impact rather than imposing equal counts.

------------------------------------------------------------------------

# Part 17 --- Maintenance Runbook

## 65. Planned Node Maintenance

**Production planning runbook — not a lab execution procedure.** An approved operator must use the exact deployed-version [maintenance mode reference](https://redis.io/docs/latest/operate/rs/clusters/maintenance-mode/), not a generic restart.

1. Confirm planned change, affected services, cluster and exact node UID. Check current status/majority and already offline or maintenance-mode nodes. Capture shard, endpoint and node capacity/placement maps; check replica synchronization and eligible destinations after node evacuation. Verify backup/recovery evidence, active operations and monitoring.
2. Define stop gates: quorum and protected failure-domain requirements, all required copies healthy, enough provisioning RAM/shard/listener/license and disk/network capacity, application latency/error thresholds. Do not begin with degraded HA, active incompatible reshard/migration, unknown capacity or ambiguous node identity.
3. For the approved target, use the documented maintenance-mode operation, which records node placement state and migrates shards/endpoints when resources permit. Example syntax for review (not runnable placeholders):

``` text
rladmin node <approved-node-id> maintenance_mode on
rladmin node <approved-node-id> maintenance_mode off
```

Review snapshot semantics and options, including whether the cluster primary should be demoted, against the deployed reference. A maintenance-mode placement snapshot is not a database backup. Do not use keep_slave_shards or any option to leave replica copies on an unavailable node as a routine shortcut. Do not overwrite a prior snapshot without explicit approval.
4. Observe operation progress. Activation alone does not authorize shutdown. Verify status shards filtered by the target node, actual endpoint bindings, recovery/sync and sufficient surviving voting members. Start OS/hardware maintenance only when required shards and endpoints have moved, placement and protection meet the approved plan, and majority remains during actual outage. The product precheck does not account for every other node simultaneously in maintenance mode: keep planned work sequential by default.
5. Return the node by the supported procedure and verify reachability/health; deactivate maintenance mode using the approved snapshot semantics. The restoration may fail, leaving the node in maintenance mode. Escalate and follow support guidance, not ad hoc quorum_only reset, especially on permanent quorum-only nodes.
6. Confirm all databases/replicas, endpoint bindings, node membership, placement, app p95/p99/error and monitoring over an approved stable window. Close only after required redundancy restores, record final actual state, and update the topology map.

If safety thresholds fail, stop initiating new changes, keep the cluster in the safest verified state and escalate per approved recovery plan. Do not forcibly interrupt internal migration/reshard or assume restoration will automatically reverse data movement. No real maintenance is required to validate this tutorial.

------------------------------------------------------------------------

# Part 18 --- Incident Runbooks

## 66. Runbook --- Node Failure

``` text
1. Record incident timestamp.
2. Identify failed/unreachable node.
3. Run cluster status.
4. Identify databases with shards on node.
5. Identify affected primary shards.
6. Identify affected replica shards.
7. Confirm failover/HA state.
8. Confirm database endpoint health.
9. Check remaining node capacity.
10. Check shard recovery/replacement.
11. Check proxy health.
12. Check application errors and latency.
13. Restore or replace failed infrastructure using supported process.
14. Confirm redundancy restoration.
15. Confirm placement remains safe.
16. Document root cause and capacity impact.
```


Check quorum and endpoint reachability first, then affected partitions, replica availability/sync, app errors and uncertain writes. Escalate loss of quorum or both shard copies to supported recovery and preserve evidence. Stop independent node restarts/removals or forced role changes; verify service and replica restoration separately before closure.

------------------------------------------------------------------------

## 67. Runbook --- Hot Shard

``` text
1. Identify hot shard.
2. Identify database.
3. Identify hosting node.
4. Capture shard CPU/ops.
5. Compare peer shards.
6. Identify hot keys.
7. Identify large keys.
8. Identify command mix.
9. Check application partitioning.
10. Check key distribution.
11. Determine whether issue is workload skew or insufficient shards.
12. Remediate application/data model where possible.
13. Consider resharding only with evidence and capacity review.
14. Validate post-change distribution.
```


Use authorized bounded diagnostics and time-correlated metrics. Distinguish hot-key skew from overall throughput/capacity; adding nodes does not split one key. Verify proposed reshard is supported, eligible resources available and recovery/cutover plan reviewed. Never forcibly interrupt a running reshard.

------------------------------------------------------------------------

## 68. Runbook --- Replica Degradation

``` text
1. Identify database.
2. Confirm replication configured.
3. Identify missing/unhealthy replica.
4. Identify primary shard.
5. Identify node/failure domain.
6. Check cluster capacity.
7. Check placement constraints.
8. Check node health.
9. Check recovery status.
10. Avoid additional maintenance while redundancy is degraded.
11. Restore redundancy using supported procedure.
12. Validate primary/replica separation.
13. Close only after HA is restored.
```


Capture actual replica HA grace/cooldown/priority, synchronization state and placement alerts (including insufficient eligible resources). If the surviving shard is the only copy, avoid risky further changes and coordinate RPO/business impact. Validate both replica sync and failure-domain separation after approved recovery.

------------------------------------------------------------------------

## 69. Runbook --- Placement Imbalance

``` text
1. Capture node inventory.
2. Capture shard inventory.
3. Count primaries/replicas per node.
4. Capture CPU per node.
5. Capture memory per node.
6. Capture network per node.
7. Capture shard-level workload.
8. Identify workload-heavy shards.
9. Identify critical-database concentration.
10. Check failure-domain distribution.
11. Determine whether imbalance is count, memory, or workload.
12. Plan supported rebalance/reshard action.
13. Validate capacity before movement.
14. Monitor during change.
15. Rebuild topology map afterward.
```


Avoid automatic rebalancing based on equal counts. Evaluate dense/sparse intent, endpoint paths, quorum capacity, protected domain, node provisioning/eligibility and license. Distinguish moving existing processes from changing database primary count. Establish recovery/rollback and stop criteria; monitor until placement and application SLO stabilize.

------------------------------------------------------------------------

# Part 19 --- Capacity Worksheet

## 70. Node Capacity Table

Use measured data for each **eligible** node and resource, with explicit units and timestamp. Include non-data quorum members separately.

| Node/domain | Eligible? | Usable RAM GiB | Peak modeled usage GiB | Provisional RAM | CPU peak / cores | Disk/flash, network | Shards/listeners / limit |
|---|---|---:|---:|---|---|---|---|
| | | | | | | | |

Do not subtract replica overhead twice; define which demand includes physical copies and which node overhead already reduces usable capacity. Verify reservations, storage type and limits from platform status and metrics, not just host free RAM.

------------------------------------------------------------------------

## 71. Database Placement Table

Record capacity, topology and criticality per database.

| Cluster / BDB UID | Primary count | Replica count | Slot/domain mapping | Configured quota bytes | Peak workload / latency | Endpoint policy | Criticality |
|---|---:|---:|---|---:|---|---|---|
| | | | | | | | |

Capture topology timestamp, engine/release, replica HA status, projected growth, actual sync and restore expectations. Compare primary-plus-replica footprints with quota definitions; flag unknowns.

------------------------------------------------------------------------

## 72. Failure Capacity Question

For each node or protected failure domain, calculate the effect of removing its voting members and data eligibility. Then evaluate whether every required slot has a surviving live copy, reachable endpoint, and a feasible destination to restore replicas without violating rack/placement, memory reservation, shard/listener/license limits, CPU, disk and network.

| Scenario | Remaining quorum? | All slots have reachable copies? | Recovery destinations + budget | Application risk | Decision |
|---|---|---|---|---|---|
| Single-node loss | | | | | |
| Rack/zone loss | | | | | |
| Node maintenance + additional failure (if required) | | | | | |

Use the conservative N+1 arithmetic from Section 32 as a necessary aggregate bound; check individual shard placement and workload as separate gates. If a protected scenario is unmodeled, unknown or fails, document the gap; do not certify readiness. Test recovery separately with stakeholder approval and a suitable isolated deployment.

------------------------------------------------------------------------

# Production Acceptance

## 73. Topology Acceptance Checklist

-   [ ] Node inventory documented.
-   [ ] Failure domains documented.
-   [ ] Database inventory documented.
-   [ ] Primary shard placement documented.
-   [ ] Replica shard placement documented.
-   [ ] Primary/replica separation validated.
-   [ ] Proxy placement documented.
-   [ ] Node CPU capacity documented.
-   [ ] Node memory capacity documented.
-   [ ] Node network considerations reviewed.
-   [ ] Shard density reviewed.
-   [ ] Per-shard workload reviewed.
-   [ ] Hot-shard risk reviewed.
-   [ ] Critical-database concentration reviewed.
-   [ ] Spare capacity reviewed.
-   [ ] Single-node failure scenario reviewed.
-   [ ] Failure-domain scenario reviewed.
-   [ ] Maintenance precheck documented.
-   [ ] Node failure runbook available.
-   [ ] Replica degradation runbook available.
-   [ ] Placement imbalance runbook available.
-   [ ] Topology diagram current.


Add release-specific gates: supported majority and failure-domain mapping, actual synchronized replicas, endpoint reachability, license and per-node provisioning limits, post-failure destination fit, restore evidence and approved maintenance/recovery plan. Mark true only with current evidence, record exclusions and owner sign-off.

------------------------------------------------------------------------

# Knowledge Validation

## 74. Questions

You should be able to answer:

1.  What is a Redis Enterprise node?
2.  What is a database shard?
3.  What is a primary shard?
4.  What is a replica shard?
5.  Why should primary and replica copies be separated?
6.  What is a failure domain?
7.  Why can node separation still be insufficient for zone-level
    resilience?
8.  What is the proxy layer used for?
9.  Why should applications avoid internal shard addresses?
10. How can you inspect nodes with `rladmin`?
11. How can you inspect shards?
12. Why is a topology diagram useful during incidents?
13. What is shard density?
14. Why does equal shard count not imply equal node load?
15. How can database averages hide a hot shard?
16. What commonly causes shard skew?
17. Why does a cluster require spare capacity?
18. Why is 90% utilization across every node risky?
19. What happens to redundancy after a failover before a new replica is
    restored?
20. Why should maintenance be delayed when the cluster is already
    degraded?
21. Why should critical-database concentration be reviewed?
22. Why might adding nodes fail to fix a hot shard?
23. What should be validated after node maintenance?
24. What should be captured during a node failure?
25. Why must placement review include workload, not only shard count?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 75. Lab Completion

-   [ ] Ran cluster status.
-   [ ] Built node inventory.
-   [ ] Identified target database.
-   [ ] Built shard inventory.
-   [ ] Paired primaries and replicas.
-   [ ] Reviewed same-node placement.
-   [ ] Reviewed failure-domain placement.
-   [ ] Built proxy inventory.
-   [ ] Calculated shard density.
-   [ ] Added CPU/memory/network context.
-   [ ] Compared per-shard workload.
-   [ ] Created topology diagram.
-   [ ] Compared `rladmin` and API data where available.
-   [ ] Completed node-loss tabletop.
-   [ ] Completed failure-domain tabletop.
-   [ ] Completed hot-shard exercise.
-   [ ] Completed low-headroom exercise.
-   [ ] Completed unequal-CPU exercise.
-   [ ] Created maintenance precheck.
-   [ ] Reviewed all incident runbooks.


Record observed date, platform/engine version, database mode, authorized target identifier, tool versions, observed output/skip reasons and review owner. Offline topology tests and tabletop work do not establish live topology, failover, or maintenance acceptance. No live cluster changes are performed.

------------------------------------------------------------------------

## 76. Key Takeaways

1.  Redis Enterprise nodes provide shared infrastructure for database
    components.
2.  Databases are divided into primary shards for distribution and
    parallelism.
3.  Replicas provide redundant shard copies when replication is enabled.
4.  Primary and replica placement determines failure tolerance.
5.  Node separation and failure-domain separation are different
    concepts.
6.  The proxy layer abstracts physical shard placement from clients.
7.  Shard placement must be understood before maintenance or incident
    response.
8.  Equal shard count does not mean equal workload.
9.  Database-wide averages can hide a saturated shard.
10. Hot keys and skew can overload one shard even when the cluster has
    free capacity.
11. Spare cluster capacity is required for failures, maintenance, and
    recovery.
12. Application recovery after failover does not necessarily mean
    redundancy is restored.
13. Maintenance should begin with a topology and capacity precheck.
14. Placement reviews must consider critical-service concentration.
15. A current topology map is an essential Redis Enterprise SRE
    artifact.

------------------------------------------------------------------------

## 77. References

Validate administration commands, API fields, placement behavior,
rack/zone configuration, and HA behavior against the documentation for
the exact Redis Enterprise / Redis Software release deployed.

-   [Redis Software terminology](https://redis.io/docs/latest/operate/rs/references/terminology/)
-   [Database clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
-   [Database durability and HA](https://redis.io/docs/latest/operate/rs/databases/durability-ha/)
-   [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
-   [Replica HA](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
-   [Shard placement policy](https://redis.io/docs/latest/operate/rs/databases/memory-performance/shard-placement-policy/)
-   [Configure shard placement](https://redis.io/docs/latest/operate/rs/databases/configure/shard-placement/)
-   [Proxy policy](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/)
-   [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
-   [Cluster licenses](https://redis.io/docs/latest/operate/rs/clusters/configure/license-keys/)
-   [Maintenance mode](https://redis.io/docs/latest/operate/rs/clusters/maintenance-mode/)
-   [Maintenance mode command](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/node/maintenance-mode/)
-   [Cluster recovery](https://redis.io/docs/latest/operate/rs/clusters/cluster-recovery/)
-   [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
-   [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
-   [REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/)
-   [Database requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
-   [Node requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/nodes/)
-   [Shard requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/)
-   [Proxy requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/proxies/)
-   [BDB object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
-   [Node object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/node/)
-   [Shard object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/shard/)
-   [Monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
-   [Resource usage metrics](https://redis.io/docs/latest/operate/rs/references/metrics/resource-usage/)
-   [Observability guidance](https://redis.io/docs/latest/operate/rs/monitoring/observability/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 07 --- Hash Slots, Key Distribution & Sharding Internals](07-hash-slots-key-distribution-sharding-internals.md)

Chapter 07 will cover:

-   key-to-shard distribution
-   hash slots and hashing concepts
-   hash tags
-   key distribution analysis
-   multi-key implications
-   hot partitions
-   skew
-   shard scaling
-   resharding concepts
-   distribution experiments
-   failure scenarios
-   troubleshooting
-   production sharding review
