# Chapter 05 — Redis Enterprise Databases, Endpoints & Configuration

[← Previous · 04](04-redis-commands-command-semantics-safe-operations.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 06 →](06-redis-enterprise-nodes-shards-proxies-placement.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Administration\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers,
Developers\
**Lab type:** Database architecture inspection, endpoint validation,
configuration audit, safe change planning, failure injection,
troubleshooting, and production acceptance

------------------------------------------------------------------------

## 1. Objective

A Redis Enterprise database is not simply a Redis process listening on a
port.

The database is a logical service managed by the Redis Enterprise
cluster. Its behavior depends on configuration such as:

-   memory limit
-   shard count
-   replication
-   persistence
-   eviction policy
-   endpoint
-   proxy behavior
-   authentication
-   TLS
-   module/capability configuration
-   placement and high-availability settings

Application teams normally connect to the database endpoint rather than
directly managing individual shards.

This chapter teaches how to inspect and reason about a Redis Enterprise
database as a production service.

**Validation scope (2026-12-22):** Static technical review for self-managed Redis Software, using a standard (non-Active-Active) database and supported management interfaces. Product versions, permissions, topology and advanced modes (OSS Cluster API, Active-Active, Flex/Auto Tiering, Kubernetes, Cloud) change available options and behavior. The lab is read-only, TLS-verified and uses an authorized disposable test environment. No live Redis Software cluster or admin API was used. No configuration change is required to complete this chapter.

By the end, you should be able to:

-   Explain the difference between a Redis Enterprise cluster and
    database.
-   Explain database, shard, endpoint, and proxy relationships.
-   Identify a database endpoint.
-   Validate DNS, TCP, TLS, authentication, and Redis protocol access.
-   Inspect database configuration through supported administration
    interfaces.
-   Understand database memory limits.
-   Understand why database memory is not the same as host free memory.
-   Identify eviction-policy intent.
-   Identify replication configuration.
-   Identify persistence configuration.
-   Identify shard count.
-   Understand why adding cluster nodes does not automatically increase
    every database's throughput.
-   Understand why changing shard count is an operational event.
-   Build a configuration baseline.
-   Compare intended and actual configuration.
-   Plan configuration changes safely.
-   Troubleshoot database configuration and endpoint failures.
-   Perform a production database configuration audit.

------------------------------------------------------------------------

# Part 1 --- Cluster vs Database

## 2. Redis Enterprise Cluster

A Redis Enterprise cluster consists of multiple Redis Enterprise nodes
managed as one platform.

Conceptually:

``` text
Redis Enterprise Cluster
|
+-- Node 1
+-- Node 2
+-- Node 3
|
+-- Database A
+-- Database B
+-- Database C
```

The cluster provides shared infrastructure for databases.

The cluster and a database are different administrative objects.


A cluster is the management and resource boundary (nodes, control plane/quorum, placement, licensing, and monitoring), not one database. A single-node lab cluster is possible; production node count, failure domains and quorum must satisfy the supported HA design. Do not infer resiliency merely from the word cluster.

------------------------------------------------------------------------

## 3. Redis Enterprise Database

A database is the logical Redis service consumed by an application.

Example:

``` text
Application
    |
    v
Database Endpoint
    |
    v
Redis Enterprise Database
    |
    +-- Primary Shard 1
    +-- Primary Shard 2
    +-- Replica Shards when replication is enabled
```

A database has configuration such as:

``` text
name
endpoint
port
memory limit
shard count
replication
persistence
eviction policy
authentication
TLS
```

Exact available settings depend on Redis Enterprise / Redis Software
release and deployment type.


A Redis Software managed database is distinct from numbered logical databases in standalone Redis. It has its own identity, capacity, data endpoint(s) and configuration. A primary shard owns part of the keyspace; replica shards are additional copies, not extra primary partitions. The database engine version and capability set may differ from the platform release.

------------------------------------------------------------------------

## 4. Shared Cluster, Independent Databases

One cluster can host multiple databases.

Example:

``` text
Cluster
|
+-- customer-cache
+-- session-cache
+-- recommendation-cache
+-- rate-limit
```

These databases may have different:

``` text
memory limits
shard counts
replication settings
persistence settings
eviction policies
security settings
```

This is one reason cluster-level health alone does not prove every
database is healthy.


Separate database endpoints, scoped identities, quotas and policies provide workload isolation, but shared nodes and proxies share CPU, RAM, disk, network and failure domains. An overloaded or poorly placed database can affect neighboring services. Use separate clusters when the required isolation, ownership, compliance or failure-domain boundaries demand it.

------------------------------------------------------------------------

# Part 2 --- Database Request Path

## 5. Logical Request Path

For the standard proxied database (OSS Cluster API disabled), the data path is conceptually:

``` text
Client resolves database hostname
  -> TCP connection to advertised endpoint
  -> verified TLS (when configured), optional client certificate
  -> Redis protocol AUTH/ACL and permitted command
  -> endpoint-bound proxy routes command to applicable shard(s)
  -> response via proxy
```

Authentication is Redis protocol activity, not a separate transport before Redis. The TLS handshake occurs before credentials or commands are sent. With OSS Cluster API enabled, a cluster-aware client discovers advertised slot endpoints and handles redirections; verify that each advertised endpoint is reachable and certificate-valid. The management UI/API has a separate management endpoint, ports, identity and access policy.

------------------------------------------------------------------------

## 6. Endpoint Abstraction

Applications should normally use the supported database endpoint.

Example conceptually:

``` text
redis-prod.example.internal:12000
```

The endpoint provides an abstraction over internal shard placement.

Applications should not normally hard-code:

``` text
node IP
shard process address
internal shard port
```

Doing so couples the application to infrastructure that the platform may
move or rebalance.


Choose the endpoint advertised for the application's network (public/private where configured) and verify DNS/failover behavior, SNI/certificate names and client reconnect settings. An IP-level TCP probe can aid network diagnosis, but do not replace the authenticated hostname with a raw IP or bypass TLS validation.

------------------------------------------------------------------------

# Part 3 --- Database Endpoint

## 7. Endpoint Components

A database endpoint generally includes:

``` text
hostname or IP
port
security mode
authentication requirements
```

Example:

``` text
redis-cache.example.internal:12000
```

TLS URI:

``` text
rediss://redis-cache.example.internal:12000
```

Plain Redis URI where explicitly configured:

``` text
redis://redis-cache.example.internal:12000
```

Production security policy should determine whether non-TLS connectivity
is acceptable.


The database configuration screen supplies endpoint and port. Redis Software's database port is allocated at creation and cannot ordinarily be changed afterward; a listener/proxy change or migration to a new database requires planned client cutover. Management UI (normally 8443) and REST API (normally HTTPS 9443) are not Redis protocol endpoints. Verify actual deployment ports, firewall and routing. This tutorial uses TLS only; plaintext connectivity is outside the executable sequence.

------------------------------------------------------------------------

## 8. DNS Validation

Linux:

``` bash
dig +time=2 +tries=1 redis-cache.example.internal
```

or:

``` bash
nslookup redis-cache.example.internal
```

Windows PowerShell:

``` powershell
Resolve-DnsName redis-cache.example.internal
```

Validate:

``` text
name resolves
expected address returned
client environment can reach the resolver
```


Run from the affected application's network namespace or an authorized equivalent, not only from an administration node. Compare returned A/AAAA records with approved endpoint bindings, DNS suffix/delegation, resolver and TTL; multiple answers can be legitimate. DNS success alone does not prove the backend is reachable.

------------------------------------------------------------------------

## 9. TCP Validation

Linux:

``` bash
nc -vz -w 3 redis-cache.example.internal 12000
```

Windows:

``` powershell
Test-NetConnection redis-cache.example.internal -Port 12000
```

TCP success proves only:

``` text
network path to the listening endpoint works
```

It does not prove:

``` text
TLS works
authentication works
authorization works
Redis command works
database is healthy
```


Use bounded checks; one established connection demonstrates reachability to a particular resolved address/port at that moment, not health of all proxy bindings or all shards. ICMP reachability is not a substitute for a TCP test.

------------------------------------------------------------------------

## 10. Redis Protocol Validation

The data-plane protocol check must use the security mode required by the endpoint. In the TLS-only lab, first establish the [Chapter 02 TLS helper](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables) and verify the certificate, then issue a single PING.

``` text
verify_tls && redis_cli PING
```

Expected: PONG when the authenticated identity has permission. NOAUTH/WRONGPASS points to authentication; NOPERM points to authorization. A successful PING demonstrates one connection and permission for one lightweight command, not successful reads/writes across every shard or application SLA. Never send a password via an unencrypted fallback, embed it in command arguments, or print it in logs.

------------------------------------------------------------------------

# Part 4 --- TLS Endpoint Validation

## 11. TLS Connection

Use the endpoint's trusted CA or approved pinned trust material, expected DNS name, and client certificate/key if mutual TLS is required. Reuse the Chapter 02 helper; its OpenSSL check establishes chain and hostname validation without transmitting Redis credentials, then redis-cli connects with TLS and its approved trust parameters. Verify both results. A separate preflight handshake does not prove hostname verification on every subsequent connection; for production clients require client-library certificate and endpoint identity checks on every connection. Do not bypass verification or silently switch to plaintext.

TLS protects the client-to-endpoint path; internode data-plane encryption, inter-cluster replication encryption and at-rest protection are separate policies. Enabling TLS for new connections does not automatically migrate existing connections; plan reconnection and validation.

------------------------------------------------------------------------

## 12. Inspect Certificate

Illustrative hostname-verifying certificate probe (replace the example host and approved CA path):
``` bash
openssl s_client -connect redis-cache.example.internal:12000 \
  -servername redis-cache.example.internal \
  -CAfile /path/to/trusted-database-ca.pem \
  -verify_hostname redis-cache.example.internal -verify_return_error \
  -showcerts </dev/null
```
For mTLS, include approved -cert and -key options as in Chapter 02. Run only against an authorized endpoint. Check process success and verification output; inspect chain, SAN, issuer and validity. Never retrieve a presented certificate and blindly designate it trustworthy. Obtain trust material through the platform/security owner.

------------------------------------------------------------------------

# Part 5 --- Administration Interfaces

## 13. Cluster Manager UI

The Redis Enterprise management UI can expose database configuration
such as:

``` text
database name
status
endpoint
memory
shards
replication
persistence
eviction
security
metrics
```

Use the UI for:

``` text
inspection
approved configuration changes
operational monitoring
```

Exact labels can differ between product releases.

------------------------------------------------------------------------

## 14. `rladmin`

rladmin is the self-managed Redis Software administration utility. Run only from an authorized cluster node/session, with platform approval. It is a privileged tool, not a Redis client; the lab uses inspection only.

``` bash
rladmin status
rladmin info cluster
```

Status includes node, database, endpoint and shard tables. The documented info subcommands include cluster, db, node and proxy (and metrics in supported releases); there is no documented info shard subcommand. Select a database by its verified ID with the documented syntax (example only):
``` text
rladmin info db db:1
rladmin info node 1
rladmin info proxy all
```
Get shard topology from rladmin status or the /v1/shards REST resource. Use status for operational state and info/API/configuration UI for settings; they do not expose identical fields. Check output scope and deployed-version reference; redact sensitive topology and configuration before sharing.

------------------------------------------------------------------------

## 15. REST API

Redis Enterprise provides management REST APIs.

Conceptual endpoints include resources for:

``` text
cluster
nodes
databases
shards
proxies
```

Examples in self-managed environments may include:

``` text
/v1/cluster
/v1/nodes
/v1/bdbs
/v1/shards
/v1/proxies
```

Authentication, endpoint address, API version, and fields must be
validated against the deployed release.

Never place administrative credentials in source code.


The default HTTPS API port is 9443 and authentication uses management Basic Auth, distinct from data-plane credentials. GET can still disclose secrets and topology. Use least-privileged management RBAC, certificate hostname verification, minimal field projections, and explicit timeouts. Never copy/paste a full database or cluster object into a ticket, Git, logs, or a change payload.

------------------------------------------------------------------------

# Part 6 --- Database Identity

## 16. Build a Database Inventory

For each production database record:

``` text
Database name:
Database ID:
Application owner:
Business owner:
Environment:
Endpoint:
Port:
TLS:
Authentication:
Memory limit:
Primary shards:
Replication:
Persistence:
Eviction policy:
Backup policy:
RPO:
RTO:
Monitoring dashboard:
Runbook:
```

This becomes the database's operational identity.


Also record platform/engine versions, cluster name/identity, endpoint binding/OSS Cluster API mode, shard placement policy and failure domains, replica-HA, quota units, Auto Tiering (if used), persistence options, data classification and ownership. Store only references to credentials, not values.

------------------------------------------------------------------------

## 17. Database ID vs Database Name

Automation should not assume a display name is always the best immutable
identifier.

Where APIs expose an internal database ID, record both:

``` text
human-readable name
database ID
```

This helps avoid ambiguity in automation and incident work.


The BDB API uses uid, a cluster-scoped database identity. IDs are not globally unique; pair with environment and cluster identity and re-verify name and endpoint before any approved change. A restored or recreated database may have a different ID. Do not assume a database name or ID taken from another cluster resolves to the intended target.

------------------------------------------------------------------------

# Part 7 --- Memory Limit

## 18. Database Memory Is Explicitly Managed

A Redis Software database memory limit is a configured capacity for the database across its primary and replica shards, not host free RAM and not just logical application data. For example (decimal units):

``` text
Primary dataset and measured dataset overhead: 8 GB
One replica per primary: approximately 8 GB additional
Total modeled footprint: 16 GB
Illustrative database limit: 20 GB
Modeled quota use: 16 / 20 = 80%
```

The example excludes additional overhead not already measured. API memory_size is expressed in bytes; shards_count is primary shard count only. Confirm metric definitions and units. With Auto Tiering/Flex, configured data capacity can span RAM and flash; RAM-to-flash ratio and disk headroom need separate analysis. Never treat 20 GB of quota as 20 GB of usable primary payload.

------------------------------------------------------------------------

## 19. Memory Limit Is a Capacity Boundary

Application data competes within the database's configured capacity.

When memory approaches the configured limit, behavior depends on factors
including:

``` text
eviction policy
persistence
replication
dataset behavior
platform overhead
workload
```

Do not wait for:

``` text
100% memory
```

before capacity planning.


Eviction is enforced at the shard level in clustered databases. A skewed shard may evict or reject writes while database-wide usage is below the configured limit. Track per-shard usage/maxmemory and per-database quota from supported metrics, plus node capacity and placement. Distinguish quota enforcement from node low-RAM handling and OS pressure.

------------------------------------------------------------------------

## 20. Memory Headroom

A production design needs headroom for:

``` text
traffic growth
temporary spikes
fragmentation
replication
persistence activity
resharding
failover
operational overhead
```

Detailed capacity engineering is covered later.


Use measured peak consumption and growth, a workload-specific warning/critical budget, and failure-domain capacity (replicas/reshard destinations must fit if a node or zone fails). For example a planning target of 75% quota use for an 18 GB modeled peak needs 24 GB quota before any separately accounted overhead; this is illustrative, not a universal vendor threshold. Cluster metrics for used database memory can include replicated and tiered data but exclude fragmentation and primary replication buffers. Model node RAM, RSS, buffers, persistence fork/copy-on-write and platform services separately; do not double-count replica or fragmentation metrics. Validate CPU, disk and network as well as RAM.

------------------------------------------------------------------------

# Part 8 --- Eviction Policy

## 21. What Eviction Means

Eviction removes eligible keys to admit writes when memory enforcement applies; expiration removes keys based on TTL independently of memory pressure. Policy choices include:

| Policy | Candidate set and intent |
|---|---|
| noeviction | Do not evict to admit memory-increasing writes; such writes can fail. |
| allkeys-lru / allkeys-lfu | All keys eligible; approximate recency/frequency-based admission tradeoff. |
| volatile-lru / volatile-lfu | Only expiring keys eligible; unsuitable if too few keys have TTL. |
| volatile-ttl | Only expiring keys; prefer shorter remaining TTLs. |
| allkeys-random / volatile-random | Random eligible key from the corresponding candidate set. |

Availability varies by engine/product; newer policies such as LRM are release-dependent. Redis LRU/LFU is approximate, not an exact global ordering. Each shard can independently trigger eviction. Evictions, TTL expirations and application invalidations have different causes; monitor them separately.

------------------------------------------------------------------------

## 22. Eviction Is an Application Decision

Ask:

``` text
Is Redis a cache?
Is Redis the system of record?
Can data be recreated?
Do all keys have TTLs?
Can any key be evicted?
```

A cache may tolerate eviction.

A source-of-truth workload may not.

Never copy an eviction policy from another database without
understanding the workload.


For a reconstructible read cache, allkeys-lfu or allkeys-lru may be reasonable candidates after measuring hit ratio and miss-load on the source. Never apply an allkeys policy to irreplaceable workflow or coordination data without explicit business approval. Use separate databases for distinct durability/eviction requirements. A volatile policy with no eligible keys can behave like noeviction; allkeys policies can remove keys with or without TTL.

------------------------------------------------------------------------

## 23. `noeviction`

Conceptually:

``` text
memory full
+
noeviction
=
writes requiring additional memory can fail
```

This can be correct for some workloads.

It can be disastrous for an application that assumes Redis will always
accept cache writes.

Application behavior must match database policy.


The noeviction policy does not guarantee durability or prevent expiration, explicit deletion, failover loss or restore mistakes. Reads and operations that do not require additional memory can still succeed; measure actual rejected writes, OOM responses, client retries and source pressure. Do not change eviction policy as an emergency shortcut without owner approval.

------------------------------------------------------------------------

# Part 9 --- Replication

## 24. Database Replication

With replication enabled, primary shards have replica copies.

Conceptually:

``` text
Database
|
+-- Primary Shard 1
|     |
|     +-- Replica Shard 1
|
+-- Primary Shard 2
      |
      +-- Replica Shard 2
```

Replication supports availability.


Standard intra-cluster replication creates one replica for each primary on another node and normally uses asynchronous replication. On primary failure, an eligible replica is promoted, but acknowledged writes can be lost. Replica HA (cluster and database settings, available eligible node, capacity and placement/failure-domain constraints) restores redundancy after promotion. Replication approximately doubles the dataset portion of memory usage, consumes network bandwidth and requires failover headroom. Validate replica synchronization and actual placement; Active-Active and inter-cluster Replica Of are different mechanisms.

------------------------------------------------------------------------

## 25. Replication Is Not Backup

Replication protects against certain runtime failures.

It does not replace:

``` text
backup
point-in-time recovery strategy
protection from logical deletion
application corruption recovery
disaster recovery planning
```

If an application deletes data and that deletion replicates, the replica
does not preserve the old logical state simply because it is a replica.


Persistence supports process/host recovery subject to its settings; backups are separate recoverable copies with independent retention, access, encryption and restore tests. A snapshot schedule is not automatically arbitrary point-in-time recovery. Define RPO/RTO, including logical corruption, cluster loss and region failure; prove them with recovery exercises.

------------------------------------------------------------------------

# Part 10 --- Persistence

## 26. Persistence Purpose

Redis Software configures disk persistence at database level. Standard documented options include none, AOF fsync every write or every second, and snapshots on supported schedules (e.g., 1, 6 or 12 hours). Verify exact release and database mode.

- None: fast disposable cache design if total loss is acceptable; replication alone does not supply durable recovery.
- AOF every write: stronger local write durability at an I/O/latency cost.
- AOF every second: trades durability window for performance; approximately one second in normal conditions is not a guaranteed RPO during storage/failure scenarios.
- Snapshots: recover to a completed snapshot, not all writes since it.

Persistence on replicated databases can target replica shards by default; primary persistence settings and tiered configurations vary. Confirm which shards actually persist, rather than inferring a client acknowledgement is always fsynced on the primary. Budget storage capacity, I/O, rewrite/snapshot overhead, fork/copy-on-write and recovery time. A persistence policy is not backup or an end-to-end business durability guarantee.

------------------------------------------------------------------------

## 27. Cache vs Durable Workload

A disposable cache may choose different persistence behavior from:

``` text
session state
critical counters
workflow state
durable application state
```

The decision should start with:

``` text
What happens if all current in-memory data is lost?
```

If the answer is:

``` text
application reloads it from the source database
```

the durability requirement differs from:

``` text
data cannot be recreated
```


For disposable caches, assess cold-start/repopulation traffic and protection of the authoritative system even when data loss is acceptable. For durable state, require approved data-loss limits, tested backup/restore, replication and persistence settings, and application consistency checks.

------------------------------------------------------------------------

# Part 11 --- Shard Count

## 28. Primary Shards

A database can be divided across multiple primary shards.

Conceptually:

``` text
Database
|
+-- Shard 1
+-- Shard 2
+-- Shard 3
+-- Shard 4
```

Keys are distributed according to Redis sharding behavior.

Sharding allows a database workload and dataset to use multiple shard
processes/resources.


In a standard Redis Software sharded database, hash slots map keys to primary shards; each shard is a process hosted by one node, and nodes can host multiple shards. A single key stays on one shard. A four-primary database with replication normally has eight shard processes, not eight primary partitions. Use the target database's hashing policy and topology rather than assuming even load.

------------------------------------------------------------------------

## 29. More Cluster Nodes Does Not Automatically Mean More Database Throughput

Suppose:

``` text
Cluster nodes = 6
Database primary shards = 2
```

Adding two cluster nodes:

``` text
Cluster nodes = 8
```

does not necessarily change:

``` text
Database primary shards = 2
```

The database still has its configured shard architecture until a
database-level operation changes it.

This is a critical capacity concept.


A larger cluster can improve placement/failover options and relieve competition if shards migrate, but more primary parallelism requires supported database scaling and suitable workload distribution. Measure per-shard main-thread CPU and latency first; a single hot key does not become parallel merely by adding nodes.

------------------------------------------------------------------------

## 30. More Shards Are Not Free

Increasing shard count can improve distribution for suitable workloads.

But it also affects:

``` text
memory overhead
replicas
placement
networking
rebalancing
operational complexity
multi-key behavior
failure domains
```

Do not use:

``` text
more shards
```

as a universal latency fix.


Confirm licensed shard count (including replica-related resource requirements), node eligibility, RAM/CPU/I/O, slots and hash-tag behavior. Additional shard processes add overhead; resharding redistributes keys, not necessarily access frequency. Scaling down primary shard count is generally not an in-place rollback in Redis Software; plan migration if reduction is required.

------------------------------------------------------------------------

# Part 12 --- Proxy and Routing

## 31. Why the Proxy Layer Matters

Applications connect to the logical database endpoint.

The Redis Enterprise routing/proxy layer can route commands to the
appropriate database shard.

Conceptually:

``` text
Client
  |
  v
Endpoint
  |
  v
Proxy
  |
  +----> Shard 1
  |
  +----> Shard 2
  |
  +----> Shard 3
```

This helps hide internal shard placement from clients.


Redis Software proxy policies include single, nodes hosting primary shards, and all nodes. More listeners may lower routing hops or increase throughput at the cost of more connections/resources; choose based on traffic and endpoint mode. OSS Cluster API introduces cluster-aware client discovery and explicit reachable endpoints. Proxy binding is separate from shard placement; capture both in the baseline.

------------------------------------------------------------------------

## 32. Endpoint Health vs Shard Health

A connection failure can originate from different layers:

``` text
DNS
network
TLS
authentication
proxy
database
shard
node
```

Therefore:

``` text
"Redis connection failed"
```

is not a root cause.

It is a symptom.


An endpoint can respond to PING while one shard is unhealthy or slow. Compare management status and per-shard/proxy metrics against application p95/p99, errors and traffic. Test the affected application network and an authorized minimal representative workload, not just a TCP probe.

------------------------------------------------------------------------

# Part 13 --- Configuration Baseline

## 33. Why Baselines Matter

Without a baseline, incident responders may not know whether a setting
changed.

Example baseline:

``` text
Database: patient-cache-prod
Memory: 100 GB
Primary shards: 4
Replication: enabled
Persistence: disabled
Eviction: allkeys-lfu
TLS: enabled
Endpoint: redis-patient.example.internal:12000
```

If shard count becomes:

``` text
2
```

or eviction becomes:

``` text
noeviction
```

you can identify drift.


This is an illustrative cache design, not a recommended universal sizing or policy. Record quota units, engine, topology, source of truth, refresh/recovery plan, ownership, actual configuration time and approved change ID. Treat volatile fields (status, counters, temporary placement) separately from intended settings.

------------------------------------------------------------------------

## 34. Configuration as Operational Data

Store approved database configuration in:

``` text
Git
IaC
configuration repository
change-management system
runbook
```

depending on organizational practice.

Do not rely only on screenshots.


Maintain a reviewed, secret-free and versioned allowlist of intended configuration. Store sensitive actual state only in an authorized restricted system; full API responses may contain credentials. Compare normalized units, types and relevant fields instead of diffing raw API JSON. Missing fields are unknown, not a false or default value. Reconcile any mismatch before applying a change; never auto-apply drift fixes blindly.

------------------------------------------------------------------------

# Part 14 --- Configuration Change Safety

## 35. Every Change Needs Context

Before modifying a database:

``` text
Why is the change needed?
What is current value?
What is target value?
Is it online?
Does it move shards?
Does it restart anything?
Does it affect memory?
Does it affect durability?
Does it affect clients?
How long can it take?
How do we validate?
How do we roll back?
```


Check feature compatibility, version-specific online-change restrictions, license, current pending operations and recovery readiness. Obtain owner and change authority approval. Define stop thresholds for latency/errors, replication, free resources and operation duration. Distinguish stopping new actions/escalating from canceling an already-started internal operation.

------------------------------------------------------------------------

## 36. Example: Memory Increase

Changing:

``` text
20 GB -> 40 GB
```

may appear low risk.

Still validate:

``` text
cluster has capacity
placement remains healthy
memory is actually the bottleneck
application growth is understood
alert thresholds are updated
```

Do not use capacity increases to hide an unbounded-key leak.


Plan the quota including primary and replicas plus measured overhead and per-node/failure-domain placement. Check whether a larger memory limit requires more primary shards under the product's sizing rules. Verify the proposed value in UI/API and resulting usage/quota and application behavior. A later decrease cannot be assumed safe if the dataset has grown; it can reject writes or evict keys.

------------------------------------------------------------------------

## 37. Example: Shard Increase

Changing:

``` text
2 primary shards -> 4 primary shards
```

is an architectural operation.

Consider:

``` text
data movement
rebalancing
CPU
network
memory
replicas
client workload
maintenance/change window
```

Observe the database throughout the operation.


Current Redis Software guidance supports scaling up by doubling current primary shard count; verify the exact version, mode, license and chosen operation. Resharding is designed to operate online but moves/synchronizes/trims data and can increase resource/latency pressure. It is an internal operation that must not be forcibly interrupted. No general in-place shard-count reduction; an approved migration/cutover to a smaller target database may be needed. Pre-plan this as recovery, not an immediate flip back.

------------------------------------------------------------------------

## 38. Example: Eviction Change

Changing:

``` text
noeviction -> allkeys-lfu
```

changes application semantics.

The database may begin removing keys under memory pressure.

This is not merely a performance tuning setting.

Application owners must understand the consequence.


Obtain Data/Application owner agreement on eligible keys and acceptable loss, assess cache refill/source capacity, stage-test representative load, and monitor evicted keys and hit/miss rates. Switching back cannot restore keys already evicted. Neither policy change nor quota increase should mask unbounded growth.

------------------------------------------------------------------------

## 39. Example: Persistence Change

Enabling or changing persistence can affect:

``` text
storage
I/O
recovery behavior
performance
operational procedures
```

Treat it as a durability architecture change.


Verify disk capacity/latency and current persistence/backup state; persistence conversion may take time. Confirm post-change completion, actual effective policy, backup/restore and application p99. Rollback does not undo any loss during a weaker policy period.

------------------------------------------------------------------------

# Hands-On Lab --- Read-Only Database Inspection (Test Environment)

## 40. Lab Goal

You will build a database configuration baseline without making
destructive changes.

The lab includes:

1.  identify database
2.  identify endpoint
3.  validate DNS
4.  validate TCP
5.  validate Redis protocol
6.  validate TLS where enabled
7.  inspect Redis server information
8.  inspect memory information
9.  inspect keyspace
10. inspect cluster/database status with administration tooling
11. inspect database configuration
12. inspect nodes
13. inspect shards
14. inspect proxies
15. build a configuration baseline
16. compare actual vs intended configuration
17. complete read-only/tabletop failure scenarios
18. create a change plan


The lab is deliberately read-only (data-plane PING/INFO, management status/configuration and REST GET). Perform diagnostic scenarios as tabletop exercises; do not inject network, authentication, TLS or configuration failures on production. Use a dedicated training database with authorized scoped identities. Treat command output as restricted operational data.

------------------------------------------------------------------------

## 41. Lab Variables

Prerequisites: an approved TLS-enabled test database, Bash (Linux/macOS or WSL), OpenSSL, approved redis-cli, DNS and TCP tools, curl and jq for the optional management API portion. A management node/session and separate authorized management identity are required for rladmin and API inspection; access to a Redis data endpoint does not grant administrative access.

In the Cluster Manager UI verify environment, cluster, database UID, endpoint and port. Obtain the verified CA/trust material and scoped credential through your approved workflow; do not use sample passwords or certificates obtained by blindly trusting a server. Configure [Chapter 02, Section 38](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables) in a fresh Bash session, substituting the actual authorized test endpoint. It defines REDIS_HOST, REDIS_PORT, REDIS_ARGS, redis_cli and verify_tls, including optional mutual TLS. Configure any requested mTLS identity before constructing the helper arrays. Disable shell tracing and never publish credentials or raw command output.


``` bash
set +x
printf 'Authorized test endpoint: %s:%s\n' "$REDIS_HOST" "$REDIS_PORT"
type redis_cli verify_tls >/dev/null
```

Stop if either helper is missing, or if endpoint/identity differs from the approved target. Run Sections 42–48 in that same session. Where tools or commands are unavailable, record the skipped checks instead of broadening privileges.

------------------------------------------------------------------------

## 42. Lab 1 --- DNS

From the application network or authorized test client:

``` bash
dig +time=2 +tries=1 "$REDIS_HOST"
# Alternative if dig is unavailable:
# nslookup "$REDIS_HOST"
```

For Windows PowerShell connectivity checks, set the approved test hostname (example only; replace before execution):

``` powershell
$env:REDIS_HOST = "redis-test.example.internal"
Resolve-DnsName -Name $env:REDIS_HOST
```

Record hostname, returned addresses, resolver, TTL and result. Confirm successful resolution from the application's network; NXDOMAIN or timeout is a failed check even if a DNS utility returned an exit code of zero.

------------------------------------------------------------------------

## 43. Lab 2 --- TCP

Run a bounded TCP connection probe (check the local nc version's timeout options).

``` bash
nc -vz -w 3 "$REDIS_HOST" "$REDIS_PORT"
```

Windows alternative (replace the example port with the verified port):

``` powershell
$env:REDIS_PORT = "12000"
Test-NetConnection -ComputerName $env:REDIS_HOST -Port ([int]$env:REDIS_PORT)
```

Record success/failure, selected address and timestamp. This is not a Redis latency benchmark. Continue only after DNS and TCP succeed.

------------------------------------------------------------------------

## 44. Lab 3 --- Redis Protocol

Verify TLS **before sending data-plane credentials** and then issue PING using the Chapter 02 helper.

``` bash
verify_tls && redis_cli PING
```

Expected: verification success and PONG. If either fails, stop and investigate the exact layer; do not fall back to plaintext. Use NOAUTH/WRONGPASS versus NOPERM to distinguish authentication from command authorization. One successful PING is not a full database health check.

------------------------------------------------------------------------

## 45. Lab 4 --- TLS

Review the certificate verification output from the previous lab. The helper makes the approved OpenSSL chain/hostname check with SNI and, where required, mutual TLS. Record trust reference, expected SAN, validity and verification outcome without recording private-key material. Production clients must validate trust and endpoint name on every connection, not merely run a separate preflight. Confirm that the Redis client actually negotiates TLS and does not bypass verification. Do not run additional connections if the initial verification fails.

------------------------------------------------------------------------

## 46. Lab 5 --- Server Information

After successful TLS/PING, use the same TLS-only helper for read-only diagnostic commands:

``` bash
redis_cli INFO server
```

Record observed engine version and relevant fields if available. Some INFO fields may be synthesized, aggregated, unavailable or have different scope through a Redis Software proxy; compare with UI/API, cluster release, and shard-level metrics. Do not treat a single server_info result as an inventory of every shard process.

------------------------------------------------------------------------

## 47. Lab 6 --- Memory Information

Inspect memory information (only if authorized):

``` bash
redis_cli INFO memory
```

Record reported allocated memory and available RSS/fragmentation/peak fields with scope and units. Do not compute cluster headroom from one INFO response. Cross-check Redis Software database used memory/limit and primary/replica per-shard usage; check node free RAM/RSS, replication buffers, and fragmentation separately. Missing fields are unknown, not zero.

------------------------------------------------------------------------

## 48. Lab 7 --- Keyspace Information

Inspect the keyspace summary:

``` bash
redis_cli INFO keyspace
```

Record key/expiry counts and average TTL if exposed, with scope and timestamp. This is not an exact scalable inventory or cross-shard snapshot. Do not use KEYS * for inventory. Use platform database/shard key count metrics and bounded traversal only when necessary.

End the data-plane portion and clear local secrets before switching to the separate authorized management session:

``` bash
unset REDISCLI_AUTH REDIS_PASSWORD
unset -f redis_cli verify_tls
```

If you need to repeat the data-plane checks later, reestablish the approved TLS helper and credentials. Do not persist or delete shared certificates.

------------------------------------------------------------------------

## 49. Lab 8 --- Cluster Status

On an authorized self-managed cluster node using a separately approved administration session:

``` bash
rladmin status
```

Record current cluster health, node roles/status, database, endpoint and shard tables. Validate the cluster identity against the lab worksheet. Prefer the UI when cluster-shell access is not permitted. No rladmin tuning, restart, migration, failover or recovery commands belong to this lab.

------------------------------------------------------------------------

## 50. Lab 9 --- Database Information

From the status output and UI, select the exact test database UID. Enter only the confirmed numeric identifier (not a name from another cluster):

``` bash
read -r -p "Confirmed test database UID: " DB_UID
if [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info db "db:$DB_UID"
else
  echo "Invalid database UID; stop" >&2
fi
```

The info command lists configuration; use status and the Configuration UI for actual database/endpoint state, configured quota, primary shards, replication, eviction and persistence. Section 56 shows the corresponding scoped API projection. Do not continue with an invalid or mismatched UID.

------------------------------------------------------------------------

## 51. Lab 10 --- Node Information

Use the documented status node table and node configuration view:

``` bash
rladmin status
rladmin info node
```

Compare eligible nodes, resource/placement status and rack/zone metadata with current monitoring. info node returns node configuration, not a full utilization time series. Do not change node configuration. If cluster-wide access is not approved, use a scoped UI view.

------------------------------------------------------------------------

## 52. Lab 11 --- Shard Information

Inspect the SHARDS table in the documented status command, not the unsupported rladmin info shard:

``` bash
rladmin status
```

Filter the displayed rows manually for the exact database ID. Record shard ID, primary (master) or replica (slave), node ID, assigned slots, status and failure domain. Use the /v1/shards projection in Section 58 as an alternative. Pair replicas to primaries by database/slot assignment, assess actual synchronization, and do not count replica rows as primaries.

------------------------------------------------------------------------

## 53. Lab 12 --- Proxy Information

Enumerate proxy configuration with the documented all selector:

``` bash
rladmin info proxy all
```

Compare with the ENDPOINTS table in rladmin status and UI proxy policy for the target database. Proxy configuration alone does not establish that an endpoint is bound or healthy. Correlate proxy/node ID, listener binding, thread/connection metrics and current topology.

------------------------------------------------------------------------

# Part 15 --- REST API Inspection

## 54. API Safety

REST API is a separate management plane using HTTPS (default 9443), management Basic Auth and minimum required role permissions. Do not reuse Redis data-plane credentials. A GET can return sensitive fields such as password-bearing BDB configuration, SMTP settings or backup destinations. Prohibit raw response logging and use a strict projection of known non-secret fields.

Set the API hostname (example only), port, trusted management CA and approved UID in the authorized **test** management session. Use curl with an interactive password prompt (username only in the argument), explicit HTTPS, certificate/hostname validation, bounded timeouts, no redirects, and no implicit curl config. No PUT, POST, PATCH or DELETE calls are part of this lab. The following helper checks the format of the approved settings and permits only listed read resources. The operator must independently confirm the target cluster, database and role; local checks do not replace RBAC.


``` bash
set +x
export API_HOST="redis-manager-test.example.internal"
export API_PORT="9443"
export API_CA="/path/to/trusted-management-ca.pem"
read -r -p "Approved read-only management username: " API_USER
read -r -p "Confirmed test database UID: " DB_UID

api_inspect() {
  local path filter response status body
  [[ "$API_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ &&
     "$API_PORT" =~ ^[1-9][0-9]{0,4}$ ]] &&
    (( API_PORT <= 65535 )) &&
    [[ -r "$API_CA" && -n "$API_USER" &&
       "$API_USER" != *:* && "$DB_UID" =~ ^[1-9][0-9]*$ ]] ||
    { echo "Missing or invalid approved API settings" >&2; return 1; }
  case "$1" in
    cluster)
      path="/v1/cluster"
      filter='if type == "object" and has("name") then {name,rack_aware} else error("unexpected cluster response") end'
      ;;
    databases)
      path="/v1/bdbs?fields=uid,name"
      filter='if type == "array" then map({uid,name}) else error("unexpected databases response") end'
      ;;
    database)
      path="/v1/bdbs/$DB_UID"
      filter='if type == "object" and ((.uid|tostring) == $uid) then {uid,name,status,memory_size,shards_count,replication,data_persistence,aof_policy,eviction_policy,tls_mode,oss_cluster,shards_placement,proxy_policy,backup} else error("unexpected database identity") end'
      ;;
    nodes)
      path="/v1/nodes"
      filter='if type == "array" then map({uid,name,status,shard_count}) else error("unexpected nodes response") end'
      ;;
    shards)
      path="/v1/shards"
      filter='if type == "array" then map(select((.bdb_uid|tostring) == $uid) | {uid,bdb_uid,node_uid,role,assigned_slots,status,detailed_status,report_timestamp}) | if length > 0 then . else error("no matching shard rows") end else error("unexpected shards response") end'
      ;;
    proxies)
      path="/v1/proxies"
      filter='if type == "array" then map({uid,threads,max_threads}) else error("unexpected proxies response") end'
      ;;
    *) echo "Unsupported read resource" >&2; return 1 ;;
  esac
  response="$(curl --disable --silent --show-error --proto '=https' \
    --request GET --connect-timeout 5 --max-time 20 \
    --cacert "$API_CA" --user "$API_USER" \
    --header 'Accept: application/json' --write-out '\n%{http_code}' \
    "https://$API_HOST:$API_PORT$path")" || {
      echo "API transport or TLS failure; stop" >&2; return 1;
    }
  status="${response##*$'\n'}"
  body="${response%$'\n'*}"
  if [[ "$status" != 200 ]]; then
    printf 'API returned HTTP %s; stop and investigate\n' "$status" >&2
    return 1
  fi
  # Reject unexpected nested objects/arrays in projected scalar fields.
  local record_check='def scalar_record: with_entries(if ((.value|type) == "object" or (.value|type) == "array") then error("unexpected non-scalar projected field") else . end);'
  printf '%s' "$body" | jq -e --arg uid "$DB_UID" "$record_check ($filter) | if type == \"array\" then map(scalar_record) else scalar_record end"
}
```

Run only after replacing the examples with the approved management endpoint and trust material, checking the exact target and verifying the role. curl prompts each request for the management password; do not store it in a variable, script or shell history. Do not run with xtrace, verbose HTTP logging, or a terminal recorder. 401 means missing/invalid management authentication, 403 means insufficient permission, 404 may mean a wrong resource/version/ID. Stop on non-200, TLS failure, mismatched identity or unexpected JSON. Treat projected output as internal operational data; unknown or null fields require release-specific verification, not assumed defaults.

------------------------------------------------------------------------

## 55. Cluster API

Inspect the cluster name and rack-awareness setting:

``` bash
api_inspect cluster
```

Compare with the approved cluster identity before further inspection. The projected result is intentionally limited; status and quorum require UI/status/metrics. Never print the raw cluster object.

------------------------------------------------------------------------

## 56. Databases API

List names and UIDs (server-side field selection), then request only the confirmed database:

``` bash
api_inspect databases &&
api_inspect database
```

Interpret the allowlisted fields: memory_size is the configured limit in bytes, shards_count counts primaries, replication is the intra-cluster replication setting, data_persistence and aof_policy describe configured durability, eviction_policy defines eligibility, tls_mode and oss_cluster govern connection behavior. Status is lifecycle state, not end-to-end application health. Check name, UID and endpoint in UI, as the API projection intentionally omits endpoint details and credentials. Use the deployed BDB object reference for missing/changed fields; null means unknown.

------------------------------------------------------------------------

## 57. Nodes API

Inspect only selected node fields:

``` bash
api_inspect nodes
```

Map UID and shard count to status/UI and current node resource metrics. Node object fields may vary; do not treat shard_count as primaries only. Use management authorization appropriate for cluster-wide views.

------------------------------------------------------------------------

## 58. Shards API

Inspect shard rows filtered by database UID:

``` bash
api_inspect shards
```

Record relevant slot ranges, roles, node IDs, detailed state and report timestamp. Map the API's legacy master/slave role terms to primary/replica. Missing rows or stale reports require verification, not automatic failover.

------------------------------------------------------------------------

## 59. Proxies API

Inspect only proxy IDs and selected thread configuration:

``` bash
api_inspect proxies
```

The proxy UID identifies its node; join with rladmin status endpoint bindings or the UI to determine whether that proxy serves this database. Thread configuration alone is not utilization or listener health. Cross-check platform proxy metrics.

When done, remove local API variables and helper (no remote configuration was changed):

``` bash
unset API_HOST API_PORT API_CA API_USER DB_UID
unset -f api_inspect
```

No raw API output, secret files or test keys are created by this lab.

------------------------------------------------------------------------

# Part 16 --- Build the Baseline

## 60. Database Baseline Worksheet

Create a timestamped, secret-free baseline from authorized UI, status, API projections, and monitoring. Record exact cluster/UID, platform/engine version and source of each observation. Normalize units (e.g., bytes vs decimal GB/GiB), booleans and supported enum values before comparing.

| Setting | Actual | Intended | Match / evidence |
|---|---|---|---|
| Cluster / database UID / name | | | |
| Platform / engine version | | | |
| Endpoint / port / DNS visibility | | | |
| TLS / mTLS / auth mode (no secrets) | | | |
| OSS Cluster API / proxy policy | | | |
| Memory limit in bytes / tiering | | | |
| Primary count / replica count | | | |
| Replication / replica HA / placement | | | |
| Persistence / AOF or snapshot policy | | | |
| Eviction / data ownership | | | |
| Backup retention / restore evidence | | | |
| Monitoring / alerts / RPO / RTO | | | |

Record unavailable fields as unknown and mismatches as configuration drift or documentation drift. Do not automatically change actual configuration to match a stale baseline. Verify owner, change record, and current approved intent first.

------------------------------------------------------------------------

# Failure Injection

## 61. Failure 1 --- Wrong Port

Tabletop exercise: assume a client attempts the wrong, non-listening port on the correct hostname. Expected symptom is connection refusal or timeout, depending on routing/firewall behavior; a port belonging to another service could instead accept a TCP connection and fail protocol validation. Compare the configured client port against the exact endpoint shown in the UI and use the bounded TCP test in Section 43 against the approved listener only. Do not probe random ports or send Redis credentials to an unverified listener.

------------------------------------------------------------------------

## 62. Failure 2 --- Wrong Password

Tabletop exercise: TCP and verified TLS succeed, but an authentication attempt returns WRONGPASS (invalid/disabled identity) or NOAUTH (authentication required). A permitted login can still return NOPERM for a particular command. Check target database, identity/ACL, secret distribution and rotation. Do not deliberately submit invalid passwords to shared environments or trigger lockout/rate limits. Any real negative test requires separate approval and a disposable scoped account; not required for this chapter.

------------------------------------------------------------------------

## 63. Failure 3 --- TLS Trust Failure

Tabletop exercise: assume an untrusted issuer or SAN mismatch; certificate/hostname verification fails before credentials are sent. Distinguish an unreadable local CA path from a genuine peer certificate trust failure. Inspect the approved CA reference, chain, SAN, time validity and mTLS requirements; re-establish the correct trust path through the platform owner. Never use insecure or plaintext fallback. No live bad-trust handshake is required.

------------------------------------------------------------------------

## 64. Failure 4 --- Configuration Drift Exercise

Assume intended:

``` text
Memory = 40 GB
Replication = enabled
Shards = 4
Eviction = allkeys-lfu
```

Actual:

``` text
Memory = 20 GB
Replication = enabled
Shards = 2
Eviction = noeviction
```

Do **not** immediately change settings.

Write:

``` text
1. observed mismatch
2. application impact
3. capacity impact
4. change dependencies
5. rollback plan
6. validation plan
```

This teaches safe administration.


Resolve the 20 GB vs 40 GB and 2 vs 4 primary-shard discrepancy using recorded units, target identity and licensed capacity. The policy change from noeviction to allkeys-lfu could irreversibly remove keys; don't combine it with the shard/limit change without a separately justified plan. Confirm replica placement, backup/restore and reshard feasibility before change approval.

------------------------------------------------------------------------

## 65. Failure 5 --- "We Added Nodes but Redis Is Still Slow"

Scenario:

``` text
Cluster before = 6 nodes
Cluster after  = 8 nodes
Database shards = still 2
```

Question:

``` text
Why might database throughput remain unchanged?
```

Answer:

The database's own shard architecture may still be unchanged.

Additional cluster capacity is not automatically equivalent to
additional parallelism for that database.


Evaluate whether existing shard main-thread CPU is saturated, whether demand is skewed to one key, and whether the proxy, network, application pool or source workload is the bottleneck. More nodes may improve placement/HA without changing primary count or throughput.

------------------------------------------------------------------------

# Troubleshooting

## 66. Endpoint Does Not Resolve

Check hostname spelling, private DNS visibility, resolver delegation/TTL and recent endpoint changes from the affected application network. Use the verified host variable after reinitializing Section 41:

``` bash
dig +time=2 +tries=1 "$REDIS_HOST"
# Alternative: nslookup "$REDIS_HOST"
```

Windows:

``` powershell
Resolve-DnsName -Name $env:REDIS_HOST
```

Do not hard-code a resolved IP as a lasting fix or bypass hostname verification.

------------------------------------------------------------------------

## 67. DNS Works but TCP Fails

Check:

``` text
port
firewall
security group
network ACL
routing
load balancer/network policy
endpoint listener
database status
```

Do not troubleshoot Redis authentication before TCP connectivity exists.

------------------------------------------------------------------------

## 68. TCP Works but Redis PING Fails

Investigate:

``` text
TLS requirement
authentication
ACL
wrong endpoint
wrong protocol
database availability
```

This narrows the problem above the network layer.


Check actual errors: certificate or handshake failure, NOAUTH/WRONGPASS, NOPERM, connection reset, protocol mismatch or command timeout. PING succeeds for one connection, not necessarily the app's full command mix.

------------------------------------------------------------------------

## 69. TLS Fails

Check:

``` text
CA trust
hostname
SAN
expiration
certificate chain
client TLS configuration
mTLS requirements
clock/time
```

Avoid insecure verification bypass as a permanent solution.


Use the hostname-verifying probe and approved trust material, not a plaintext retry or --insecure/-k. Verify existing connections are recycled during certificate or TLS policy changes as required.

------------------------------------------------------------------------

## 70. Authentication Fails

Check:

``` text
username
password
ACL/user state
secret rotation
client secret version
wrong database
authentication mode
```

Do not repeatedly retry invalid credentials at high rate.

------------------------------------------------------------------------

## 71. Database Is Up but Application Is Slow

Inspect:

``` text
client latency
connection pool
command mix
hot keys
big keys
shard CPU
memory pressure
evictions
network
proxy
application retries
```

A healthy status flag does not prove workload health.

------------------------------------------------------------------------

## 72. Memory Near Limit

Check:

``` text
dataset growth
key count
TTL behavior
evictions
large keys
unbounded collections
fragmentation
traffic growth
replication/persistence overhead
```

Do not immediately increase memory before identifying the cause.


Distinguish quota pressure, skewed shard maxmemory/evictions, and node physical RAM/RSS pressure. Track OOM/rejected writes, database and shard eviction rate, cache misses and source load. Check quota accounting includes replica footprint and that node headroom can accommodate recovery. Avoid broad key scans or emergency eviction-policy changes.

------------------------------------------------------------------------

## 73. One Shard Is Hot

Investigate:

``` text
hot key
key distribution
command distribution
large key
application partitioning
shard count
CPU
```

Increasing cluster node count alone may not fix a shard-level workload
hotspot.

------------------------------------------------------------------------

## 74. Replica Missing or Unhealthy

Check:

``` text
database replication configuration
node health
placement
capacity
failure-domain availability
replica status
recent node event
```

Replication health is part of database health.


Confirm actual replica state, replication lag/sync status and eligible failure-domain capacity. Escalate degraded redundancy; distinguish a promoted replica from restored redundancy. Do not initiate arbitrary failover or migration while recovery/sync is in progress.

------------------------------------------------------------------------

# Part 17 --- Production Change Runbook

## 75. Pre-Change

Document:

``` text
Database:
Database ID:
Environment:
Application owner:
Current configuration:
Requested configuration:
Reason:
Risk:
Expected data movement:
Expected client impact:
Maintenance window:
Rollback:
Validation:
Monitoring:
Approvals:
```


Include platform/engine versions, target UID, change order/dependencies, expected async operation and lifecycle state, current backups/readiness, license, failure-domain occupancy, resource headroom, rollback feasibility, on-call owners and objective stop/observe thresholds.

------------------------------------------------------------------------

## 76. Capture Baseline

Before changing anything:

``` text
database status
endpoint connectivity
memory
latency
operations/sec
shard placement
replication health
node health
error rate
evictions
```

Save timestamps.


Capture UTC timestamps and normalized units, approved actual configuration projection, per-shard/endpoint metrics, backup/restore evidence and recent alerts. Preserve restricted evidence outside public Git.

------------------------------------------------------------------------

## 77. Execute One Controlled Change

The lab produces a plan only. For an approved real change, verify exact cluster and UID again, confirm no incompatible action in progress, and use the release-supported Cluster Manager UI/API/CLI. For a standard memory-limit increase, the UI typically offers Databases > selected database > Configuration > Edit > Capacity > Memory limit > Save. Present current and target values in bytes/approved display units. Preview with the change owner and execute only within the approved window; do not copy a full BDB JSON object into an update request.

Some changes can be asynchronous; confirm operation status and completion rather than treating initial HTTP success as completed work. Use the release's action/status documentation. Avoid simultaneous unrelated quota, reshard, persistence, eviction and TLS changes unless required by documented dependencies. Never forcibly interrupt an in-progress reshard.

------------------------------------------------------------------------

## 78. Observe During Change

Watch:

``` text
database status
shard state
node CPU
memory
network
latency
errors
client reconnects
replication
data movement
```

Stop/escalate according to the approved change plan if safety thresholds
are crossed.


Monitor shard synchronization, persistence and free disk, cache hit/miss rates, rejected writes and source load as well as application p95/p99 and errors. If thresholds are crossed, stop initiating new changes and escalate per plan; do not kill an internal operation that must finish.

------------------------------------------------------------------------

## 79. Post-Change Validation

Validate:

``` text
endpoint resolves
TCP works
TLS works
authentication works
PING works
application transactions work
database healthy
shards healthy
replicas healthy
latency normal
errors normal
memory expected
configuration equals target
```


Confirm actual resulting settings (not only the request), no pending incompatible action, healthy replicas/placement, approved synthetic transactions, and a stable observation window against the baseline. Use a scoped authorized canary; never write or delete arbitrary production keys. Retain change evidence and update the intended-state record only after approval.

------------------------------------------------------------------------

## 80. Rollback

Rollback must be operation-specific and validated before change approval:

| Change | Recovery/rollback consideration |
|---|---|
| Memory increase | Reducing afterward requires checking current data and per-shard limits, replicas and eviction behavior; do not shrink below safe capacity. |
| Primary shard increase | Redis Software generally does not reduce shard count in place; plan tested migration/cutover to a replacement database, including synchronization, consistency, client routing and fallback. Do not interrupt resharding. |
| Eviction policy | Restoring the previous policy does not restore already evicted data. Refill or restore from the verified authoritative source as appropriate. |
| Persistence | Reverting policy does not restore writes lost during an interval with weaker durability. Validate backup, storage and recovery. |
| Endpoint/TLS | Preserve trusted identities and reachability; plan client reconnection/cutover and validate end-to-end. |

Specify the authorized decision owner, stop thresholds, operation state, recovery steps and validation. If reverting is unsafe or unsupported, invoke the approved recovery/migration plan and vendor support rather than improvising a reverse operation.

------------------------------------------------------------------------

# Part 18 --- Incident Runbooks

## 81. Runbook --- Database Endpoint Failure

``` text
1. Record timestamp and affected application.
2. Confirm exact database endpoint and port.
3. Resolve DNS.
4. Test TCP.
5. Test TLS if enabled.
6. Test authentication.
7. Test Redis PING.
8. Check database status.
9. Check proxy status.
10. Check shard status.
11. Check node status.
12. Check recent configuration changes.
13. Check network changes.
14. Restore service using the failed layer's remediation.
15. Validate application traffic.
16. Document root cause and prevention.
```


Use failure layer evidence; if one endpoint is reachable, still check all applicable bindings/shards and affected client network. Escalate security verification failures, don't bypass trust. Restore connectivity only through supported change procedures; validate the application's actual requests.

------------------------------------------------------------------------

## 82. Runbook --- Database Memory Pressure

``` text
1. Confirm database and memory limit.
2. Capture current memory utilization.
3. Capture growth trend.
4. Check key count.
5. Check TTL behavior.
6. Check eviction metrics.
7. Check large/big keys.
8. Check unbounded collections/streams.
9. Check recent deployment or traffic growth.
10. Confirm eviction policy.
11. Confirm persistence/replication context.
12. Determine whether issue is leak, growth, or legitimate capacity.
13. Remediate data model/lifecycle where appropriate.
14. Increase capacity only with cluster headroom validation.
15. Monitor after remediation.
```


Escalate when OOM/eviction/SLO thresholds are breached. Bound diagnostics; preserve source-of-truth traffic and avoid bulk deletes, broad KEYS/SCAN or policy changes as automatic remediation. Validate per-shard and node pressure separately after correction.

------------------------------------------------------------------------

## 83. Runbook --- Configuration Drift

``` text
1. Retrieve approved baseline.
2. Retrieve actual database configuration.
3. Diff settings.
4. Identify when drift occurred.
5. Identify actor/change record where available.
6. Assess application impact.
7. Determine whether intended state or documentation is wrong.
8. Obtain approval for correction.
9. Apply one controlled correction.
10. Validate database health.
11. Update configuration source of truth.
12. Add automated drift detection where practical.
```


Treat API payloads as sensitive; use approved field projections. Compare normalized version-specific intended vs actual state while excluding volatile metrics. Preserve change audit evidence and review changes; drift automation must not blindly modify settings.

------------------------------------------------------------------------

## 84. Runbook --- Shard Capacity Problem

``` text
1. Identify affected database.
2. Record primary shard count.
3. Record replica configuration.
4. Map shards to nodes.
5. Capture per-shard CPU/workload.
6. Check hot keys.
7. Check big keys.
8. Check key distribution.
9. Check command mix.
10. Check memory per shard.
11. Determine whether problem is skew or insufficient parallelism.
12. Validate cluster capacity for resharding.
13. Create approved shard-change plan if required.
14. Observe data movement and latency during change.
15. Validate distribution after change.
```


Consider single-key skew, proxy and network before resharding; verify target supported shard count, license, replica HA and capacity in failed-node scenario. Establish recovery/cutover path before resharding and never stop the internal operation abruptly.

------------------------------------------------------------------------

# Part 19 --- Production Review

## 85. Database Design Review Template

``` text
Database name:
Environment:
Owner:
Use case:
Source of truth:
Endpoint:
TLS:
Authentication:
Expected dataset:
Growth/month:
Memory limit:
Primary shards:
Replication:
Persistence:
Eviction:
Backup:
RPO:
RTO:
Peak ops/sec:
Latency SLO:
Connection estimate:
Hot-key risk:
Big-key risk:
Monitoring:
Alerts:
Runbook:
Capacity review date:
```


Also document cluster identity, engine/platform release, proxy/OSS Cluster API mode, failure domains, replication and replica HA, RAM-to-flash if tiered, quota bytes and measured primary/replica footprint, projected node headroom, source load on misses, backup restore evidence and minimum management/data ACLs.

------------------------------------------------------------------------

## 86. Configuration Anti-Patterns

Avoid:

``` text
unknown database owner
no configuration baseline
no memory headroom
unbounded cache growth
eviction policy copied without workload review
replication assumed to be backup
persistence enabled without I/O/recovery analysis
hard-coded node/shard addresses
adding cluster nodes and assuming DB automatically scales
changing shard count during an incident without capacity analysis
TLS disabled for convenience
credentials embedded in scripts
configuration changes without rollback
```

------------------------------------------------------------------------

# Lab Acceptance

## 87. Hands-On Checklist

-   [ ] Identified database endpoint.
-   [ ] Resolved endpoint DNS.
-   [ ] Tested TCP.
-   [ ] Tested Redis protocol.
-   [ ] Verified TLS chain and expected hostname before data-plane commands.
-   [ ] Inspected `INFO server`.
-   [ ] Inspected `INFO memory`.
-   [ ] Inspected `INFO keyspace`.
-   [ ] Ran `rladmin status` where available.
-   [ ] Identified target database.
-   [ ] Identified database ID.
-   [ ] Recorded memory limit.
-   [ ] Recorded shard count.
-   [ ] Recorded replication state.
-   [ ] Recorded persistence state.
-   [ ] Recorded eviction policy.
-   [ ] Inspected node information.
-   [ ] Inspected shard placement.
-   [ ] Inspected proxy information.
-   [ ] Performed read-only REST API inspection where available.
-   [ ] Built actual-vs-intended configuration table.
-   [ ] Completed wrong-port tabletop exercise.
-   [ ] Completed authentication failure tabletop exercise.
-   [ ] Completed TLS trust failure tabletop exercise.
-   [ ] Completed configuration drift exercise.
-   [ ] Completed scale-vs-shard exercise.
-   [ ] Created a safe configuration change plan.


Record test date, platform/engine versions, mode, tools, permissions, exact test identifier, observed results, skips and review owner. Mark checks only after execution; tabletop scenarios are not live failure tests. This static review did not run a live lab.

------------------------------------------------------------------------

# Knowledge Validation

## 88. Questions

You should be able to answer:

1.  What is the difference between a Redis Enterprise cluster and
    database?
2.  What is a database endpoint?
3.  Why should applications avoid direct shard addresses?
4.  What layers exist between an application and Redis data?
5.  What does successful TCP connectivity prove?
6.  What does it not prove?
7.  Why should certificate and endpoint identity verification never be bypassed in the approved TLS workflow?
8.  What is `rladmin` used for?
9.  What is the Redis Enterprise REST API used for?
10. Why record both database name and database ID?
11. What does a database memory limit represent?
12. Why is host free memory not equivalent to database memory capacity?
13. Why is eviction policy an application-semantic decision?
14. What can happen under `noeviction` when memory is exhausted?
15. Why is replication not backup?
16. Why does persistence require performance and recovery consideration?
17. What is a primary shard?
18. Why does adding cluster nodes not automatically increase database
    throughput?
19. Why is increasing shard count an operational event?
20. What does the proxy/routing layer do?
21. Why is a configuration baseline important?
22. Why should configuration changes be performed one controlled change
    at a time?
23. What should be validated after a database change?
24. Why should memory pressure be investigated before simply increasing
    memory?
25. What can cause one shard to be much hotter than others?

------------------------------------------------------------------------

# Production Acceptance Checklist

## 89. Database Readiness

Before production approval:

-   [ ] Database owner documented.
-   [ ] Application owner documented.
-   [ ] Database ID recorded.
-   [ ] Endpoint documented.
-   [ ] DNS path validated.
-   [ ] Network path validated.
-   [ ] TLS policy documented.
-   [ ] Authentication documented.
-   [ ] Secrets stored securely.
-   [ ] Memory limit capacity-tested.
-   [ ] Growth forecast documented.
-   [ ] Memory headroom defined.
-   [ ] Shard count justified.
-   [ ] Replication requirement documented.
-   [ ] Persistence requirement documented.
-   [ ] Eviction policy justified.
-   [ ] Backup strategy documented.
-   [ ] RPO documented.
-   [ ] RTO documented.
-   [ ] Monitoring dashboard available.
-   [ ] Alerts configured.
-   [ ] Configuration baseline stored.
-   [ ] Drift process defined.
-   [ ] Change runbook available.
-   [ ] Endpoint failure runbook available.
-   [ ] Memory pressure runbook available.
-   [ ] Shard capacity runbook available.
-   [ ] Recovery ownership defined.


Require evidence of capacity under node/failure-domain loss, tested backup restore and measured RPO/RTO, exact endpoint/TLS and client behavior, replica synchronization/placement and operational change approval. Document not-applicable items and deviations with owner acceptance; the checklist is a gate, not a claim that all environments satisfy it.

------------------------------------------------------------------------

## 90. Key Takeaways

1.  A Redis Enterprise database is a managed logical service, not merely
    a Redis process.
2.  Applications should normally connect through the database endpoint.
3.  DNS, TCP, TLS, authentication, proxy, shard, and node are separate
    troubleshooting layers.
4.  Database configuration defines important application behavior.
5.  Memory limits require planned headroom.
6.  Eviction policy must match the workload's data semantics.
7.  Replication improves availability but does not replace backup.
8.  Persistence is a durability decision with operational consequences.
9.  Shard count determines database parallelism and placement
    characteristics.
10. Adding cluster nodes does not automatically reshard every database.
11. More shards are not automatically better.
12. Configuration baselines make drift detectable.
13. Redis configuration should be treated as controlled operational
    data.
14. Configuration changes need baselines, monitoring, validation, and
    rollback planning.
15. Production database administration should be driven by workload
    evidence rather than guesswork.

------------------------------------------------------------------------

## 91. References

Validate all commands, API fields, configuration names, and supported
features against documentation for the exact Redis Enterprise / Redis
Software release deployed in your environment.

-   [Database settings](https://redis.io/docs/latest/operate/rs/databases/configure/)
-   [Connect to a database](https://redis.io/docs/latest/operate/rs/databases/connect/)
-   [Proxy policies](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/)
-   [Database clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
-   [High availability and durability](https://redis.io/docs/latest/operate/rs/databases/durability-ha/)
-   [Replica HA](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
-   [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
-   [Memory and performance](https://redis.io/docs/latest/operate/rs/databases/memory-performance/)
-   [Eviction policies](https://redis.io/docs/latest/operate/rs/databases/memory-performance/eviction-policy/)
-   [Database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
-   [TLS](https://redis.io/docs/latest/operate/rs/security/encryption/tls/enable-tls/)
-   [Encryption](https://redis.io/docs/latest/operate/rs/security/encryption/)
-   [redis-cli](https://redis.io/docs/latest/operate/rs/references/cli-utilities/redis-cli/)
-   [INFO command](https://redis.io/docs/latest/commands/info/)
-   [rladmin](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/)
-   [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
-   [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
-   [REST API authentication and permissions](https://redis.io/docs/latest/operate/rs/references/rest-api/)
-   [Database requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
-   [Cluster requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/cluster/)
-   [Node requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/nodes/)
-   [Shard requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/)
-   [Proxy requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/proxies/)
-   [BDB object fields](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
-   [Node object fields](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/node/)
-   [Shard object fields](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/shard/)
-   [Resource usage metrics](https://redis.io/docs/latest/operate/rs/references/metrics/resource-usage/)
-   [Monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
-   [Observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
-   [Redis Software shard-count reduction FAQ](https://redis.io/faq/doc/14w9ge7v9r/how-to-reduce-the-number-of-shards-in-a-redis-enterprise-database)

------------------------------------------------------------------------

# Next Chapter

[Chapter 06 --- Redis Enterprise Nodes, Shards, Proxies & Placement](06-redis-enterprise-nodes-shards-proxies-placement.md)

Chapter 06 will cover:

-   Redis Enterprise node architecture
-   shard processes
-   primary and replica placement
-   proxy placement
-   failure domains
-   rack/zone awareness
-   node capacity
-   shard density
-   placement inspection
-   node loss behavior
-   resource imbalance
-   hands-on topology mapping
-   safe failure simulations
-   troubleshooting
-   node/shard placement runbooks
-   production acceptance checklist
