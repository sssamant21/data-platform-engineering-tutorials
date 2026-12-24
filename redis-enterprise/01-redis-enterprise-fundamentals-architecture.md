# Chapter 01 — Redis Enterprise Fundamentals & Architecture

[Curriculum](MASTER-LAYOUT.md) · [Next · 02 →](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Operations\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers\
**Lab type:** Read-mostly architecture inspection + isolated test-key
operations

------------------------------------------------------------------------

## 1. Objective

This chapter builds the foundation required to operate Redis Enterprise
safely in production.

By the end of the chapter, you should be able to:

-   Explain what Redis Enterprise / Redis Software provides beyond a
    standalone Redis server.
-   Distinguish a cluster, node, database, shard, primary shard, replica
    shard, proxy, and database endpoint.
-   Trace a client request through the Redis Enterprise data path.
-   Explain the difference between sharding, replication, persistence,
    backup, and Active-Active.
-   Explain why adding a cluster node does not automatically make one
    database faster.
-   Connect to a test database with `redis-cli`.
-   Inspect the platform with `rladmin`.
-   Query basic cluster objects with the Redis Enterprise REST API.
-   Identify primary and replica shard placement.
-   Verify that the database is reachable and that a test key is stored
    correctly.
-   Recognize basic architectural failure conditions before making
    production changes.

**Validation scope (2026-12-22):** Static documentation review against current Redis Software and Redis command references. Exact deployed software/database versions, topology and client compatibility must be verified before execution. No live environment was used for this review.

This is intentionally an architecture and inspection chapter.
Destructive failover, shard migration, node removal, persistence
changes, and production tuning are covered in later chapters.

------------------------------------------------------------------------

## 2. Product Terminology

Current Redis documentation commonly refers to the self-managed
enterprise platform as **Redis Software**.

In many organizations and existing deployments, the product is still
commonly called **Redis Enterprise**.

Throughout this tutorial:

> **Redis Enterprise** refers to the self-managed Redis Software
> platform unless a section explicitly discusses Redis Cloud or Redis
> Open Source.

Do not assume that commands or architecture described for Redis Cloud
are identical to a self-managed Redis Enterprise cluster.

------------------------------------------------------------------------

## 3. Redis Open Source vs Redis Enterprise

A Redis application still sends normal Redis commands such as:

``` text
GET
SET
DEL
HGET
HSET
INCR
EXPIRE
XADD
```

Redis Enterprise adds a platform around Redis to operate databases
across multiple nodes.

Major enterprise capabilities include:

-   Cluster management
-   Database lifecycle management
-   Transparent sharding
-   Primary/replica placement
-   Automatic failover
-   Rack/zone awareness
-   Persistence
-   Backup and recovery
-   Database endpoints and proxy routing
-   Authentication and access control
-   TLS and certificate management
-   Metrics and alerting
-   REST APIs
-   Administrative CLI tools
-   Active-Active geo-distribution
-   Auto Tiering / Flex
-   Kubernetes deployment and operation

A useful mental model is:

``` text
Redis commands
      |
      v
Redis database
      |
      v
Redis Enterprise platform
      |
      +-- routing
      +-- sharding
      +-- replication
      +-- failover
      +-- placement
      +-- security
      +-- persistence
      +-- monitoring
      +-- lifecycle management
```

------------------------------------------------------------------------

## 4. Core Architecture

A simplified Redis Enterprise architecture looks like this:

``` text
                     APPLICATIONS
                         |
                         |
                 Redis database endpoint
                         |
                         v
                +------------------+
                | Enterprise Proxy |
                +------------------+
                   /      |      \
                  /       |       \
                 v        v        v
             Primary   Primary   Primary
             Shard 1   Shard 2   Shard 3
                |         |         |
                v         v         v
             Replica   Replica   Replica
             Shard 1   Shard 2   Shard 3

        +--------------------------------------+
        |       Redis Enterprise Cluster       |
        |                                      |
        | Node 1       Node 2       Node 3     |
        | shards       shards       shards     |
        | proxy        proxy        proxy      |
        | services     services     services   |
        +--------------------------------------+
```

The application should normally connect to the **database endpoint**,
not directly to an individual shard process.

------------------------------------------------------------------------

## 5. Cluster

A Redis Enterprise cluster is a group of nodes managed as one platform.

The cluster provides the resource pool used by databases.

Cluster-level responsibilities include:

-   Node membership
-   Resource management
-   Shard placement
-   Endpoint placement
-   Cluster policies
-   Rack/zone awareness
-   Administrative services
-   Monitoring
-   Failover coordination

For production, Redis recommends an odd number of nodes with a minimum of three. Cluster quorum supports coordinated decisions during node and network failures; an isolated single-node lab cannot enable normal database replication for HA. A quorum-only node participates in decisions but does not host database shards or endpoints. Select node count, failure domains and spare capacity together rather than assuming three nodes alone guarantee availability.

### Important

A Redis Enterprise **cluster** is not the same thing as a Redis
database.

One cluster can host many databases.

``` text
Redis Enterprise Cluster
|
+-- Database A
+-- Database B
+-- Database C
+-- Database D
```

Each database can have different:

-   memory limits
-   shard counts
-   replication settings
-   persistence settings
-   authentication
-   endpoints
-   modules/capabilities
-   operational policies

------------------------------------------------------------------------

## 6. Node

A node is a machine or runtime instance participating in the Redis
Enterprise cluster.

Depending on deployment architecture, a node might be:

-   a physical server
-   a virtual machine
-   a cloud VM
-   a containerized Redis Enterprise node

A node can host multiple Redis shard processes.

Conceptually:

``` text
Node 1
|
+-- Proxy
+-- Primary shard for DB-A
+-- Replica shard for DB-B
+-- Primary shard for DB-C
+-- Enterprise platform processes
```

Another node could contain:

``` text
Node 2
|
+-- Proxy
+-- Replica shard for DB-A
+-- Primary shard for DB-B
+-- Replica shard for DB-C
+-- Enterprise platform processes
```

Redis Enterprise manages placement rather than requiring the application
to understand which node owns a key.

------------------------------------------------------------------------

## 7. Database

A Redis Enterprise database is the application-facing logical Redis
service.

A database normally has:

-   a name
-   an ID
-   an endpoint
-   a port
-   a memory limit
-   one or more shards
-   optional replicas
-   security configuration
-   optional persistence
-   optional additional capabilities

Applications should think in terms of the database endpoint rather than
individual cluster nodes.

Example conceptual endpoint:

``` text
cache-prod.example.internal:12000
```

The endpoint hides the underlying shard placement from the application.

------------------------------------------------------------------------

## 8. Shards

A shard is an individual Redis instance responsible for part of a
database's data.

A database can contain:

``` text
1 shard
```

or:

``` text
many shards
```

Sharding allows the workload and dataset to be distributed.

Example:

``` text
Database: customer-cache

Primary shard 1
Primary shard 2
Primary shard 3
Primary shard 4
```

When replication is enabled:

``` text
Primary 1  ---> Replica 1
Primary 2  ---> Replica 2
Primary 3  ---> Replica 3
Primary 4  ---> Replica 4
```

Redis Software places a primary shard and its corresponding replica on separate nodes when database replication is enabled. Rack/zone awareness adds failure-domain separation; check the actual topology and available capacity.

------------------------------------------------------------------------

## 9. Why Sharding Matters

A Redis shard is a major unit of compute and memory processing.

If one database has only one primary shard, simply adding more nodes to
the cluster does not automatically split that database's workload across
those nodes.

This distinction is critical:

``` text
More cluster nodes
        !=
Automatically more database throughput
```

Database throughput depends on factors including:

-   shard count
-   key distribution
-   command complexity
-   CPU consumption
-   network throughput
-   proxy capacity
-   data structures
-   pipelining
-   client behavior
-   hot keys
-   memory pressure

Later performance chapters will test these factors directly.

------------------------------------------------------------------------

## 10. Primary Shards

Primary shards process application writes for their portion of the
keyspace.

Simplified flow:

``` text
Client
  |
  v
Endpoint / Proxy
  |
  v
Correct Primary Shard
```

The primary executes the operation and returns the result through the
request path.

------------------------------------------------------------------------

## 11. Replica Shards

When database replication is enabled, primary shards have corresponding
replica shards.

Conceptually:

``` text
Primary shard
     |
     | replication
     v
Replica shard
```

The replica follows the primary through asynchronous replication. A successful write response from the primary does not necessarily mean the replica has received the write. If failover occurs before replication catches up, recently acknowledged writes can be lost. Replication supports HA, not a zero-RPO guarantee.

If a primary fails, Redis Enterprise can promote the replica to primary, subject to surviving healthy replicas and the cluster's failure-handling requirements.

This supports **high availability**.

Replication is not the same as backup.

If the application intentionally deletes a key and the deletion
replicates successfully, the replica also receives that deletion.

------------------------------------------------------------------------

## 12. Proxy

Redis Enterprise includes proxy processes that route database traffic.

The application sends Redis operations to the database endpoint.

The proxy determines where the request should go.

Simplified request path:

``` text
Application
    |
    v
Database Endpoint
    |
    v
Enterprise Proxy
    |
    +------> Shard 1
    |
    +------> Shard 2
    |
    +------> Shard 3
```

The proxy allows applications to use standard Redis clients without
needing to understand physical shard placement.

This abstraction is one of the most important architectural differences between directly managing individual Redis processes and operating Redis Enterprise. With a standard proxied database, a non-cluster-aware client normally connects to the configured database endpoint. A database may bind one proxy, proxies on primary-shard nodes, or proxies on all eligible nodes, depending on policy and release. If the OSS Cluster API is enabled, use a compatible cluster-aware client: it discovers topology and connects to advertised proxy endpoints, not physical Redis shard processes. Verify the applicable hashing policy, feature restrictions, and client compatibility before enabling that API.

------------------------------------------------------------------------

## 13. Database Endpoint

The database endpoint is the application-facing network location for the
database.

Typically it consists of:

``` text
hostname + port
```

Applications should normally use this endpoint.

Avoid designing applications around a particular Redis Enterprise node
unless the deployment architecture explicitly requires it.

The underlying shard or endpoint placement can change during:

-   failover
-   maintenance
-   migration
-   rebalancing
-   node replacement

The endpoint abstraction allows the platform to manage those changes. Existing TCP connections may still break during failover or maintenance; clients must reconnect, re-resolve DNS where required, and use bounded retries. Never assume a failed write is safe to retry without considering command idempotency.

------------------------------------------------------------------------

## 14. Request Flow --- Read

Consider:

``` redis
GET customer:1001
```

Conceptually:

``` text
1. Client sends GET customer:1001
2. Request reaches database endpoint
3. Enterprise proxy receives request
4. Key is mapped to the appropriate shard
5. Request is forwarded to that shard
6. Redis executes GET
7. Result returns through the proxy
8. Client receives the value
```

Diagram:

``` text
Client
  |
  | GET customer:1001
  v
Endpoint
  |
  v
Proxy
  |
  | route key
  v
Primary shard
  |
  | value
  v
Proxy
  |
  v
Client
```

------------------------------------------------------------------------

## 15. Request Flow --- Write with Replication

Consider:

``` redis
SET customer:1001 active
```

Simplified flow:

``` text
Client
  |
  v
Endpoint / Proxy
  |
  v
Primary Shard
  |
  +---- update data
  |
  +---- replicate ----> Replica Shard
```

Redis replication behavior and acknowledgment guarantees require more
nuance than this simplified diagram. Later chapters cover replication
consistency, `WAIT`, persistence, and durability.

For this chapter, remember:

> The application writes through the endpoint; the primary owns the
> write; replication maintains another copy for HA.

------------------------------------------------------------------------

## 16. Sharding vs Replication

These solve different problems.

### Sharding

Purpose:

``` text
Scale workload and dataset across multiple Redis instances.
```

Example:

``` text
DB
|
+-- Primary shard 1
+-- Primary shard 2
+-- Primary shard 3
```

### Replication

Purpose:

``` text
Maintain another copy for availability.
```

Example:

``` text
Primary 1 -> Replica 1
Primary 2 -> Replica 2
Primary 3 -> Replica 3
```

### Combined

``` text
                 DATABASE
                    |
       +------------+------------+
       |            |            |
   Primary 1    Primary 2    Primary 3
       |            |            |
   Replica 1    Replica 2    Replica 3
```

A production database often uses both.

------------------------------------------------------------------------

## 17. High Availability vs Durability

These terms must not be treated as synonyms.

### High Availability

Goal:

> Keep the database serving traffic when components fail.

Typical mechanisms:

-   replication
-   automatic failover
-   replica HA
-   rack/zone awareness
-   resilient endpoint placement

### Durability

Goal:

> Reduce the risk of losing acknowledged data.

Typical mechanisms can include:

-   AOF persistence
-   RDB snapshots
-   replication
-   backups
-   application-level recovery strategy

Replication helps availability but should not be considered a replacement for backup or a complete durability strategy. Define RPO (acceptable data loss measured in time or operations) and RTO (acceptable time to restore service) for each database. Active-Active is a separate, multi-cluster deployment pattern, not local replica HA: participating clusters can accept writes, and Redis uses asynchronous replication and conflict-free replicated data types (CRDTs) to converge after concurrent updates. Applications can observe different values before convergence; validate command-specific semantics and regional failover/failback. Active-Active does not replace backups, and application connectivity failover requires its own design.

------------------------------------------------------------------------

## 18. Persistence

Redis is fundamentally an in-memory data platform; supported tiered-storage configurations may extend capacity beyond RAM. Persistence (recovering data from disk after restart) is distinct from tiering (capacity/storage placement).

Redis Enterprise can persist database data to disk using supported
persistence modes.

Conceptually:

``` text
Redis memory
    |
    +---- AOF
    |
    +---- RDB snapshots
```

Persistence involves tradeoffs among:

-   durability
-   disk I/O
-   CPU
-   latency
-   recovery time
-   storage capacity

Persistence configuration deserves its own production lab and is covered
later.

Do not change persistence settings in production merely to experiment
with this chapter.

------------------------------------------------------------------------

## 19. Rack / Zone Awareness

Replication only protects against infrastructure failure when copies are
separated appropriately.

Bad placement conceptually:

``` text
Rack A
|
+-- Primary
+-- Replica
```

A rack failure can remove both.

Preferred architecture:

``` text
Rack / Zone A        Rack / Zone B
     |                    |
  Primary              Replica
```

Redis Enterprise rack/zone awareness helps enforce failure-domain
separation.

This becomes especially important in cloud environments where nodes are
distributed across availability zones.

------------------------------------------------------------------------

## 20. Replica High Availability

Consider this failure:

``` text
Node 1
Primary A

Node 2
Replica A
```

If Node 1 fails:

``` text
Replica A -> promoted to Primary A
```

The database is serving again, but now there may temporarily be only one
surviving copy.

Replica HA can create/migrate a new replica onto an eligible node so
redundancy is restored.

Conceptually:

``` text
Before failure:

Node 1              Node 2
Primary A           Replica A

After Node 1 failure:

Node 2              Node 3
Primary A           New Replica A
```

Capacity matters. Replica HA must be enabled at both cluster and database levels for automatic replica migration. The cluster needs an eligible node with enough available DRAM that does not host the corresponding primary and meets placement requirements such as rack awareness. Recovery may wait for configured grace/cooldown periods. Check restored redundancy rather than assuming promotion immediately recreates the second copy.

------------------------------------------------------------------------

## 21. Management Plane vs Data Plane

For operational thinking, separate application traffic from
administrative traffic.

### Data plane

Application operations:

``` text
GET
SET
HGET
HSET
INCR
XADD
JSON.GET  # if supported by the database's JSON capability
FT.SEARCH # if supported by the database's Search capability
```

Usually accessed through:

``` text
redis-cli
application Redis clients
```

### Management plane

Platform operations:

-   inspect cluster
-   inspect nodes
-   inspect databases
-   inspect shards
-   configure databases
-   migrate shards
-   perform administrative failover
-   manage policies

Common interfaces include:

``` text
Cluster Manager UI
rladmin
REST API
```

Do not confuse:

``` bash
redis-cli
```

with:

``` bash
rladmin
```

They operate at different layers.

------------------------------------------------------------------------

## 22. Administrative Interfaces

### Cluster Manager UI

Web interface used for:

-   cluster status
-   database management
-   configuration
-   monitoring
-   alerts
-   security
-   operational workflows

### `redis-cli`

Used to communicate with a Redis database.

Example:

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" -h "$REDIS_HOST" -p "$REDIS_PORT" --askpass PING
```

### `rladmin`

Administrative utility for Redis Enterprise.

Common inspection commands include:

``` bash
rladmin status
rladmin info cluster
rladmin info db
rladmin info node
rladmin info proxy
```

These read-only commands are documented for current Redis Software. For example, use `rladmin info db db:1` to inspect database ID 1, `rladmin info node 3` for node 3, or `rladmin info proxy all` for all proxy configuration. `rladmin status` displays topology and health; `info` primarily displays configuration. The exact available syntax and fields can depend on product version.

Always check:

``` bash
rladmin help
```

before performing an unfamiliar administrative operation.

### REST API

Redis Enterprise provides a REST API for automation and platform
integration.

Typical resource families include:

``` text
/v1/cluster
/v1/nodes
/v1/bdbs
/v1/shards
/v1/proxies
```

Use least-privileged credentials and never embed production passwords in
source code.

------------------------------------------------------------------------

# Hands-On Lab --- Inspect Redis Enterprise Architecture

## 23. Lab Goal

You will:

1.  Verify the database endpoint.
2.  Test database connectivity.
3.  Create isolated tutorial keys.
4.  Inspect cluster status.
5.  Inspect nodes.
6.  Inspect databases.
7.  Inspect shards.
8.  Inspect proxies/endpoints.
9.  Use the REST API for read-only inspection.
10. Map the logical database to its physical architecture.
11. Perform basic troubleshooting.
12. Clean up test keys.

------------------------------------------------------------------------

## 24. Lab Safety

Run this lab against:

``` text
development
test
staging
training
```

Prefer a non-production database.

If production access is unavoidable:

-   run approved read-only inspection commands only
-   do not create, modify or delete tutorial keys; skip steps 4, 5, 18, failure exercises, optional distribution and cleanup
-   do not fail over shards
-   do not migrate shards
-   do not remove nodes
-   do not tune cluster settings
-   do not change persistence
-   do not change replication
-   do not flush the database

Never run `FLUSHDB` or `FLUSHALL` as part of this tutorial.

------------------------------------------------------------------------

## 25. Lab Variables

Use a dedicated disposable test database. Record the Redis Software, database engine and client versions, and confirm the endpoint, credentials, authorized scope and TLS trust chain. Install approved versions of redis-cli (check that it supports -e and --raw), curl, openssl, and optionally jq. The full command sequence uses Bash (Linux/macOS or WSL on Windows).

``` bash
export REDIS_HOST="redis-test.example.internal"
export REDIS_PORT="12000"
export REDIS_CA_CERT="/path/to/trusted-database-ca.pem"
export REDIS_USER=""  # Set the ACL username if required
export CLUSTER_HOST="redis-cluster.example.internal"
export API_PORT="9443"
export API_CA_CERT="/path/to/trusted-management-ca.pem"
export API_USER="lab-viewer@example.internal"
export DATABASE_NAME="tutorial-cache"

REDIS_ARGS=(-h "$REDIS_HOST" -p "$REDIS_PORT" --tls --cacert "$REDIS_CA_CERT")
if [[ -n "$REDIS_USER" ]]; then
  REDIS_ARGS+=(--user "$REDIS_USER")
fi

read -rsp "Redis test password: " REDISCLI_AUTH
printf '\n'
export REDISCLI_AUTH

redis_cli() {
  redis-cli -e --raw "${REDIS_ARGS[@]}" "$@"
}

# Read-only helper: curl prompts for the password.
api_get() {
  curl --fail --silent --show-error --connect-timeout 5 --max-time 30 \
    --cacert "$API_CA_CERT" --user "$API_USER" \
    --header "Accept: application/json" \
    "https://$CLUSTER_HOST:$API_PORT$1"
}
```

Use trusted certificates and the verified endpoint hostname. For mutual TLS, add the approved client certificate and private key using --cert and --key. Never disable certificate verification. For a deliberately non-TLS isolated local lab only, omit TLS arguments after verifying the endpoint configuration; never send production credentials over plaintext. If OSS Cluster API is enabled, use a supported cluster-aware client (redis-cli -c) and ensure every advertised endpoint is reachable and trusted. The environment variable reduces command-line exposure but is still sensitive; clear it after the lab. Prefer approved secret management for automation.

For PowerShell network checks:

``` powershell
$env:REDIS_HOST="redis-test.example.internal"
$env:REDIS_PORT="12000"
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

Do not commit passwords, client private keys or sensitive evidence.

------------------------------------------------------------------------

## 26. Step 1 --- Verify Network Connectivity

Linux:

``` bash
nc -vz "$REDIS_HOST" "$REDIS_PORT"
```

PowerShell:

``` powershell
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

Expected result:

``` text
TCP connection succeeds
```

If it fails, investigate:

-   DNS
-   firewall
-   security group
-   network policy
-   load balancer
-   endpoint configuration
-   wrong port
-   routing

Do not immediately assume Redis itself is down.

------------------------------------------------------------------------

## 27. Step 2 --- Connect with `redis-cli`

Use the connection helper configured in Section 25 for every lab command.

``` bash
redis_cli PING
```

Expected: PONG. Resolve connectivity, certificate, authentication or authorization errors before continuing. For one-off access, use --askpass with the same approved endpoint and verified TLS parameters. PING establishes connectivity, not complete service health.

------------------------------------------------------------------------

## 28. Step 3 --- Inspect Basic Redis Information

Use the same connection helper:

``` bash
redis_cli INFO server
redis_cli INFO clients
redis_cli INFO memory
redis_cli INFO stats
```

Identify database engine version, uptime, connected clients, memory, operations, cache hits/misses and evictions where available. Do not assume endpoint-level INFO represents an individual physical shard or all cluster nodes; verify metric scope and fields for the deployed release. Use the management API, Cluster Manager and platform metrics for per-shard and cluster observations.

------------------------------------------------------------------------

## 29. Step 4 --- Create an Isolated Test Key

**Write exercise — disposable non-production database only.** Start a fresh run. Confirm the approved database and write scope before explicitly enabling the local guard below. It is not an authorization mechanism.

``` bash
export LAB_WRITES_APPROVED=yes
RUN_ID="$(openssl rand -hex 16)"
[[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || { echo "Invalid run ID"; exit 1; }
LAB_PREFIX="tutorial:chapter01:$RUN_ID"
LAB_KEYS=()
printf 'Run prefix: %s\n' "$LAB_PREFIX"

lab_write() {
  if [[ "$LAB_WRITES_APPROVED" != yes || ! "$LAB_PREFIX" =~ ^tutorial:chapter01:[0-9a-f]{32}$ || "$2" != "$LAB_PREFIX:"* ]]; then
    echo "Write scope not approved or run prefix invalid" >&2
    return 1
  fi
  redis_cli "$@"
}

# Record only keys confirmed as newly created in this disposable lab.
lab_create() {
  local expected="$1"
  shift
  local key="$2" exists reply
  exists="$(redis_cli EXISTS "$key")" || return 1
  if [[ "$exists" != 0 ]]; then
    echo "Key already exists; do not use this prefix" >&2
    return 1
  fi
  reply="$(lab_write "$@")" || return 1
  if [[ "$reply" != "$expected" ]]; then
    echo "Unexpected creation response; stop and investigate" >&2
    return 1
  fi
  LAB_KEYS+=("$key")
  printf '%s\n' "$reply"
}

lab_create OK SET "$LAB_PREFIX:hello" redis-enterprise NX EX 300
```

Expected: OK. If creation fails, stop; never overwrite or delete a pre-existing key. The helper checks for an existing key and records successful new keys for cleanup. The existence check and creation are not an atomic general-purpose ownership mechanism; this relies on an exclusive random namespace in a disposable test database. If an operation times out with an unknown outcome, reconcile that exact test key before retrying or cleaning up. Retain the prefix and key list.

``` bash
redis_cli GET "$LAB_PREFIX:hello"
redis_cli TTL "$LAB_PREFIX:hello"
```

Expected: redis-enterprise and a TTL from 0 to 300 seconds before expiration. TTL -2 means the key is absent; -1 means it has no expiration.

------------------------------------------------------------------------

## 30. Step 5 --- Test Multiple Data Types

Continue only after the successful test-key creation in Section 29. Run against the same disposable database and unique run prefix:

``` bash
lab_create OK SET "$LAB_PREFIX:user:1001:name" Alice NX EX 300
lab_create 2 HSET "$LAB_PREFIX:user:1001" profile_status active region us-east
lab_write EXPIRE "$LAB_PREFIX:user:1001" 300
lab_create 1 INCR "$LAB_PREFIX:requests"
lab_write EXPIRE "$LAB_PREFIX:requests" 300
lab_create 3 LPUSH "$LAB_PREFIX:events" event1 event2 event3
lab_write EXPIRE "$LAB_PREFIX:events" 300
```

Check responses after each command; stop on unexpected results. The separate EXPIRE calls demonstrate semantics but are not atomic with creation; interruption can leave a key without TTL, so retain the prefix for cleanup. Do not blindly retry INCR or LPUSH after timeouts (they are non-idempotent).

``` bash
redis_cli GET "$LAB_PREFIX:user:1001:name"
redis_cli HGETALL "$LAB_PREFIX:user:1001"
redis_cli GET "$LAB_PREFIX:requests"
redis_cli LRANGE "$LAB_PREFIX:events" 0 -1
```

Expected in a clean run: Alice, two hash fields, counter 1, and list event3, event2, event1. The goal is to verify normal Redis operations through the Enterprise endpoint.

------------------------------------------------------------------------

## 31. Step 6 --- Inspect Cluster Status with `rladmin`

Log in to a Redis Enterprise node with appropriate administrative
access.

Run:

``` bash
rladmin status
```

Study the output.

Depending on version and configuration, you should be able to identify
information about:

-   nodes
-   databases
-   shards
-   endpoints
-   status

Do not modify anything.

Capture the following for the lab worksheet:

``` text
Cluster node count:
Database name:
Database ID:
Database endpoint:
Primary shard count:
Replica shard count:
```

------------------------------------------------------------------------

## 32. Step 7 --- Inspect Cluster Configuration

Run:

``` bash
rladmin info cluster
```

Review the cluster configuration.

Look for information related to:

-   cluster state
-   policies
-   replica HA
-   placement behavior
-   other platform settings

The exact fields vary by version.

Do not change cluster configuration in Chapter 01.

------------------------------------------------------------------------

## 33. Step 8 --- Inspect Databases

Run:

``` bash
rladmin info db
```

If your version requires or supports a database identifier, inspect the
target database specifically.

Use:

``` bash
rladmin help
```

or:

``` bash
rladmin help info
```

to confirm syntax for the installed version.

Identify:

``` text
Database ID
Database name
Memory limit
Shard count
Replication status
Endpoint
```

------------------------------------------------------------------------

## 34. Step 9 --- Inspect Nodes

Run:

``` bash
rladmin info node
```

Map the cluster:

``` text
Node ID | Host/IP | Status | Rack/Zone | Notes
--------|---------|--------|-----------|------
        |         |        |           |
        |         |        |           |
        |         |        |           |
```

Questions:

1.  How many nodes are present?
2.  Are all nodes healthy?
3.  Are rack/zone IDs configured?
4.  Is capacity reasonably distributed?
5.  Are any nodes reporting an unexpected state?

Do not conclude that a node is overloaded based on one metric.
Performance analysis comes later.

------------------------------------------------------------------------

## 35. Step 10 --- Inspect Shards

Use `rladmin status` and supported `rladmin info` commands to identify
shard placement.

Build a table:

``` text
Database | Shard | Role    | Node | Status
---------|-------|---------|------|-------
         |       | primary |      |
         |       | replica |      |
```

Validate:

> A primary shard and its corresponding replica should not be on the
> same node.

If rack/zone awareness is enabled, also verify appropriate
failure-domain separation.

------------------------------------------------------------------------

## 36. Step 11 --- Inspect Proxy Information

Run:

``` bash
rladmin info proxy
```

Review the proxy configuration/status.

Do not tune proxy policy yet.

Understand the relationship:

``` text
database endpoint
      |
      v
active proxy path
      |
      v
database shards
```

A database can be healthy at the shard level while client traffic still
experiences a networking or endpoint/proxy problem.

This distinction becomes important during incidents.

------------------------------------------------------------------------

## 37. Step 12 --- REST API Health Check

Use the TLS-verified read-only management API helper from Section 25.

``` bash
api_get /v1/cluster
```

Expected: HTTP 200 and a JSON cluster object. The --fail option makes HTTP errors return a nonzero curl exit code. Investigate TLS trust, endpoint, authentication and permissions rather than weakening security. Redact sensitive cluster output from tickets or screenshots.

------------------------------------------------------------------------

## 38. Step 13 --- List Nodes with REST API

``` bash
api_get /v1/nodes
```

Optional formatting if jq is installed:

``` bash
set -o pipefail
api_get /v1/nodes | jq .
```

Compare node identity and status with rladmin status. The API schema may differ by deployed release.

------------------------------------------------------------------------

## 39. Step 14 --- List Databases with REST API

``` bash
api_get /v1/bdbs
```

Optional filter using jq:

``` bash
api_get /v1/bdbs | jq --arg name "$DATABASE_NAME" '.[] | select(.name == $name)'
```

Record the target database ID, name, endpoint/port, memory limit, replication and primary shard count. Validate field names against the deployed release's database API object.

------------------------------------------------------------------------

## 40. Step 15 --- Inspect Shards with REST API

Prefer a database-specific request after identifying the numeric database ID:

``` bash
read -rp "Numeric test database ID: " DATABASE_ID
[[ "$DATABASE_ID" =~ ^[0-9]+$ ]] || { echo "Invalid database ID"; exit 1; }
api_get "/v1/bdbs/$DATABASE_ID/shards"
```

If authorized, compare the cluster-wide list:

``` bash
api_get /v1/shards
```

Match database ID, shard ID, role, node and status. Some API fields use master/slave for primary/replica. Do not assume shard IDs equal database IDs.

------------------------------------------------------------------------

## 41. Step 16 --- Inspect Proxies with REST API

``` bash
api_get /v1/proxies
```

Correlate proxy configuration with endpoint and shard placement using rladmin status. The proxy list alone does not establish which proxy serves application traffic.

------------------------------------------------------------------------

## 42. Step 17 --- Build the Physical Map

Using your observations, create a map similar to:

``` text
Database: tutorial-cache
Endpoint: redis-test.example.internal:12000

                   Endpoint
                      |
                      v
                  Proxy path
                      |
          +-----------+-----------+
          |                       |
          v                       v
      Primary 1               Primary 2
        Node 1                  Node 2
          |                       |
          v                       v
      Replica 1               Replica 2
        Node 3                  Node 3
```

Your real layout may differ.

The objective is to understand how a logical database maps onto physical
cluster resources.

------------------------------------------------------------------------

## 43. Step 18 --- Verify Key Behavior

Test counter behavior only in the isolated database from Section 29.

``` bash
lab_create OK SET "$LAB_PREFIX:counter" 0 NX EX 300
lab_write INCR "$LAB_PREFIX:counter"
lab_write INCR "$LAB_PREFIX:counter"
lab_write INCR "$LAB_PREFIX:counter"
redis_cli GET "$LAB_PREFIX:counter"
redis_cli TTL "$LAB_PREFIX:counter"
```

Proceed with increments only if SET returned OK. Expected final value: 3 in a fresh, uninterrupted run. INCR preserves the existing TTL; check that it is set. This validates a simple endpoint operation, not the entire physical request path or failover.

------------------------------------------------------------------------

## 44. Lab Failure Exercise 1 --- Wrong Port

Non-production only: identify a known unused port on an approved test host before running this check.

``` bash
read -rp "Known unused test port: " UNUSED_PORT
nc -vz -w 3 "$REDIS_HOST" "$UNUSED_PORT"
```

Expected: connection refused or timeout. This is a network-layer failure, not proof of a database outage. If it unexpectedly succeeds, stop; do not send Redis credentials to the port. Check DNS, routing, firewall, endpoint, port, TLS, authentication, proxy and database state.

------------------------------------------------------------------------

## 45. Lab Failure Exercise 2 --- Authentication Failure

Non-production only, using a disposable test identity and approval for one deliberate failed login. Check lockout/rate-limit policies first; skip if it could affect shared identities.

``` bash
redis-cli "${REDIS_ARGS[@]}" --askpass PING
```

At the masked prompt enter an intentionally incorrect test password once. Expect an authentication error (do not retry). Verify the original authorized connection:

``` bash
redis_cli PING
```

Expected: PONG. If the valid connection fails, investigate identity state instead of repeatedly retrying.

------------------------------------------------------------------------

## 46. Lab Failure Exercise 3 --- Expiration

Create a short-lived key in the isolated run namespace:

``` bash
lab_create OK SET "$LAB_PREFIX:expire-test" value NX EX 10
redis_cli GET "$LAB_PREFIX:expire-test"
redis_cli TTL "$LAB_PREFIX:expire-test"
sleep 11
redis_cli GET "$LAB_PREFIX:expire-test"
redis_cli TTL "$LAB_PREFIX:expire-test"
```

Expected: value and expiring TTL before expiration, then a nil reply and TTL -2 after expiration (non-interactive CLI formatting may show a blank value). If creation did not return OK, stop and investigate. Expiration is normal, not corruption.

------------------------------------------------------------------------

## 47. Optional Lab --- Observe Distribution

Only when approved in the isolated test environment, create up to 100 short-lived keys using the run prefix:

``` bash
for i in $(seq 1 100); do
  lab_create OK SET "$LAB_PREFIX:key:$i" "$i" NX EX 300 || break
done
```

Inspect shard metrics and placement with management tools. This is a distribution exercise, not a benchmark; do not infer exact key placement from unsupported assumptions.

------------------------------------------------------------------------

## 48. Cleanup

Run cleanup only in the same disposable database using this run's original successful prefix. Never reuse a namespace from a failed collision check. Delete only known test keys one at a time, avoiding cross-slot multi-key limitations. Skip this step in a read-only production inspection.

``` bash
printf 'Cleanup %s on %s:%s\n' "$LAB_PREFIX" "$REDIS_HOST" "$REDIS_PORT"
for key in "${LAB_KEYS[@]}"; do
  lab_write DEL "$key"
done
# Verify absence (0 = absent) of the keys confirmed created:
for key in "${LAB_KEYS[@]}"; do
  redis_cli EXISTS "$key"
done
unset REDISCLI_AUTH LAB_WRITES_APPROVED
unset -f redis_cli lab_write lab_create api_get
```

Keys that expired normally return 0 from DEL. Record and investigate errors or surviving keys before declaring cleanup complete. Do not use FLUSHDB, FLUSHALL, unbounded KEYS scans or broad deletion patterns.

------------------------------------------------------------------------

# Troubleshooting

## 49. `redis-cli` Cannot Connect

Check:

``` text
1. DNS resolution
2. Endpoint hostname
3. Endpoint port
4. Firewall/security group
5. Kubernetes/network policy if applicable
6. TLS requirement
7. Proxy/endpoint availability
8. Database status
```

Useful tests:

``` bash
nslookup "$REDIS_HOST"
nc -vz "$REDIS_HOST" "$REDIS_PORT"
```

PowerShell:

``` powershell
Resolve-DnsName $env:REDIS_HOST
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

------------------------------------------------------------------------

## 50. TCP Works but `PING` Fails

Investigate:

``` text
authentication
TLS configuration
ACL permissions
database state
client configuration
```

Do not treat successful TCP connectivity as proof that Redis
authentication is correct.

------------------------------------------------------------------------

## 51. Database Is Up but Application Is Slow

Do not immediately restart Redis.

Start by separating the layers:

``` text
Application
    |
Client pool
    |
Network
    |
Endpoint / Proxy
    |
Shard
    |
CPU / Memory
```

Capture evidence:

``` text
latency
connection count
timeouts
retries
shard CPU
proxy CPU
memory
evictions
network
hot keys
big keys
command mix
```

Later chapters provide the complete performance investigation workflow.

------------------------------------------------------------------------

## 52. One Node Is Down

Ask:

``` text
Did the cluster retain quorum?
Were primary shards on that node?
Were replicas available?
Did automatic failover occur?
Is replica redundancy being restored?
Is rack/zone placement still valid?
Is there enough capacity on surviving nodes?
```

Do not remove or replace the failed node until you understand the
current cluster state.

------------------------------------------------------------------------

## 53. Primary and Replica Placement Looks Wrong

Do not manually move shards based solely on a screenshot.

First verify:

``` bash
rladmin status
rladmin info cluster
rladmin info node
```

Then check:

-   database replication configuration
-   rack/zone configuration
-   available memory
-   node status
-   placement policy
-   ongoing migration/recovery
-   replica HA state

Escalate before changing placement in production.

------------------------------------------------------------------------

## 54. REST API Returns 401

Likely causes:

``` text
wrong username
wrong password
missing credentials
```

Verify authentication first. HTTP 403 indicates the authenticated identity lacks the required permission; confirm the approved role rather than changing access controls to make a lab work.

------------------------------------------------------------------------

## 55. REST API TLS Error

Do not automatically add:

``` bash
-k
```

to production scripts.

Instead validate:

-   certificate chain
-   hostname
-   CA trust
-   expiration
-   correct management endpoint

Use a verified trust chain or approved pinned trust material, including for a self-signed lab certificate. Do not bypass TLS identity verification.

------------------------------------------------------------------------

# Production Engineering Concepts

## 56. Capacity Is Shared

A Redis Enterprise cluster can host multiple databases.

Example:

``` text
Cluster
|
+-- session-cache
+-- patient-cache
+-- api-rate-limit
+-- application-config
```

Even when databases are logically separate, they ultimately consume
cluster resources such as:

-   CPU
-   RAM
-   network
-   storage
-   node capacity

This is why cluster capacity planning matters.

------------------------------------------------------------------------

## 57. Database Isolation Is Not Infinite

Separate databases provide useful administrative and workload
boundaries, but they do not create physically independent hardware
unless deployed that way.

A noisy workload can still contribute to shared resource pressure.

Production monitoring therefore needs both:

``` text
database-level metrics
```

and:

``` text
node/cluster-level metrics
```

------------------------------------------------------------------------

## 58. Avoid One Giant Shared Keyspace

Where application architecture permits, avoid placing unrelated services
into one giant database simply because Redis supports many keys.

Separate databases can improve:

-   ownership
-   memory governance
-   access control
-   blast-radius management
-   monitoring
-   capacity planning
-   troubleshooting

The correct design depends on workload and operational requirements.

------------------------------------------------------------------------

## 59. Key Names Matter

Prefer predictable namespaces.

Example:

``` text
service:entity:id:attribute
```

Examples:

``` text
patient360:session:12345
claims:cache:member:98765
auth:ratelimit:user:1001
```

Avoid ambiguous keys such as:

``` text
123
data
cache1
temp
```

Key-design details are covered in Chapter 03.

------------------------------------------------------------------------

## 60. TTL Is an Architecture Decision

TTL should not be chosen arbitrarily.

Ask:

``` text
How stale may the data become?
How expensive is a cache miss?
How quickly can the source system recover?
What happens if millions of keys expire together?
How is invalidation performed?
```

TTL strategy affects:

-   correctness
-   memory
-   hit ratio
-   source database load
-   cache stampedes
-   recovery behavior

------------------------------------------------------------------------

## 61. Replication Is Not Backup

This is a critical production rule.

Replication protects availability from certain failures.

It does not inherently protect against:

``` text
bad application writes
accidental DEL
logical corruption
incorrect bulk update
credential misuse
```

because those operations can replicate.

A recovery strategy may require:

-   persistence
-   backups
-   source-of-truth reconstruction
-   application-level geographic recovery design (Active-Active can support regional resilience but is not a backup)
-   application-level replay

depending on the use case.

------------------------------------------------------------------------

## 62. Cache vs System of Record

For a pure cache:

``` text
Source database = authoritative
Redis = rebuildable
```

For other Redis use cases:

``` text
sessions
streams
counters
leaderboards
rate limits
operational state
```

the recovery requirements may be very different.

Never apply one durability policy to every Redis database without
understanding its data semantics.

------------------------------------------------------------------------

# Incident Thinking

## 63. Basic Failure Domains

A Redis Enterprise incident can occur at several layers:

``` text
Application
Client library
DNS
Network
Load balancer
Endpoint
Proxy
Shard
Database
Node
Cluster
Rack / Zone
Storage
Authentication
TLS
External dependency
```

A good SRE does not jump directly to:

``` text
"Redis is slow."
```

Instead ask:

``` text
Which layer is failing?
What evidence proves it?
What changed?
What is the blast radius?
```

------------------------------------------------------------------------

## 64. Architecture-Based Triage

When an application reports Redis errors:

### Step 1 --- Establish scope

``` text
one client?
one service?
one database?
multiple databases?
one node?
whole cluster?
```

### Step 2 --- Test endpoint

``` redis
PING
```

### Step 3 --- Inspect database

``` bash
rladmin status
```

### Step 4 --- Inspect nodes/shards

Check:

``` text
primary status
replica status
node health
migrations
failovers
```

### Step 5 --- Check resources

``` text
CPU
memory
network
connections
latency
evictions
```

### Step 6 --- Correlate timeline

Compare:

``` text
application errors
platform alerts
deployments
batch jobs
traffic spikes
maintenance
node events
```

This becomes the foundation of the later incident runbooks.

------------------------------------------------------------------------

# Operational Runbook

## 65. Runbook --- Application Cannot Reach Redis

``` text
1. Record affected application and database.
2. Record incident start time.
3. Resolve endpoint DNS.
4. Test endpoint TCP port.
5. Verify TLS requirements.
6. Verify authentication.
7. Run PING from an approved host.
8. Check rladmin status.
9. Check database status.
10. Check endpoint/proxy state.
11. Check shard state.
12. Check node state.
13. Review recent failover/migration events.
14. Determine blast radius.
15. Avoid configuration changes until evidence identifies the failing layer.
```

------------------------------------------------------------------------

## 66. Runbook --- Suspected Node Failure

``` text
1. Confirm the node state.
2. Identify databases/shards hosted by the node.
3. Determine whether affected shards were primary or replica.
4. Confirm automatic failover status.
5. Verify application availability.
6. Verify surviving primary/replica topology.
7. Check replica HA/recovery activity.
8. Check surviving-node capacity.
9. Verify rack/zone redundancy.
10. Preserve logs and timestamps.
11. Do not remove the node until recovery impact is understood.
12. Follow the dedicated HA/failure runbook in later chapters.
```

------------------------------------------------------------------------

# Validation

## 67. Architecture Questions

You should be able to answer all of these without guessing:

1.  What is a Redis Enterprise cluster?
2.  What is a node?
3.  What is a database?
4.  What is a shard?
5.  What is the difference between primary and replica shards?
6.  What does the Enterprise proxy do?
7.  What is the database endpoint?
8.  Why does the application not need to know shard placement?
9.  What problem does sharding solve?
10. What problem does replication solve?
11. Why is replication not backup?
12. What does rack/zone awareness protect against?
13. What is replica HA?
14. What is the difference between `redis-cli` and `rladmin`?
15. Why does adding a node not automatically scale a one-shard database?

------------------------------------------------------------------------

## 68. Hands-On Acceptance Checklist

Complete the following:

-   [ ] Resolve the Redis database hostname.
-   [ ] Verify the endpoint port.
-   [ ] Connect using `redis-cli`.
-   [ ] Receive `PONG`.
-   [ ] Create a namespaced test key.
-   [ ] Read the test key.
-   [ ] Verify its TTL.
-   [ ] Inspect `INFO server`.
-   [ ] Inspect `INFO memory`.
-   [ ] Inspect `INFO stats`.
-   [ ] Run `rladmin status`.
-   [ ] Inspect cluster configuration.
-   [ ] Identify the target database.
-   [ ] Identify its endpoint.
-   [ ] Identify its shard count.
-   [ ] Identify primary shards.
-   [ ] Identify replica shards.
-   [ ] Identify node placement.
-   [ ] Inspect proxy information.
-   [ ] Query the REST API.
-   [ ] List nodes using the API.
-   [ ] List databases using the API.
-   [ ] List shards using the API.
-   [ ] Draw the database's physical architecture.
-   [ ] Test a single authentication failure only if approved for a disposable identity; otherwise record as deferred.
-   [ ] Test key expiration.
-   [ ] Remove and verify absence of this run's confirmed tutorial keys; record any unresolved, ambiguous writes.
-   [ ] Record deployed versions, test identity scope, timestamp, actual results and any deferred checks (without secrets).
-   [ ] Confirm no production configuration was modified.

------------------------------------------------------------------------

## 69. Production Readiness Checklist

Before considering the architecture understood, verify that the team
knows:

``` text
Cluster size
Node sizing
Failure domains
Database inventory
Database ownership
Memory limits
Shard counts
Replication settings
Persistence settings
Backup requirements
Endpoints
TLS requirements
Authentication model
Monitoring location
Alert ownership
Recovery expectations
RPO
RTO
```

Unknown answers should become operational follow-up items.

------------------------------------------------------------------------

## 70. Key Takeaways

1.  Redis Enterprise is a platform for operating Redis databases across
    a cluster.
2.  Applications connect to a database endpoint rather than individual
    shards.
3.  Enterprise proxies route commands to the appropriate shards.
4.  Sharding scales a database across multiple Redis instances.
5.  Replication creates additional copies for high availability.
6.  Primary and corresponding replica shards should be separated across
    failure domains.
7.  Replica HA helps restore redundancy after failure.
8.  Persistence and backup address different durability/recovery
    concerns from replication.
9.  `redis-cli` operates against Redis data; `rladmin` operates against
    the Enterprise platform.
10. The REST API enables management automation.
11. Adding nodes increases cluster capacity, but database scaling still
    depends on shard/workload design.
12. Production troubleshooting should follow the request path rather
    than immediately blaming Redis.

------------------------------------------------------------------------

## 71. Completion

**Learner acceptance (pending until the lab is executed):** Explain and inspect:

``` text
Client
  |
  v
Database Endpoint
  |
  v
Enterprise Proxy
  |
  v
Primary Shard --------> Replica Shard
              async replication
```

and map those components to the actual Redis Enterprise cluster used in
your lab.

------------------------------------------------------------------------

## Official References

Use the version selector in the official documentation to match the installed Redis Software release and database engine version. The following links support the architecture and command review; live acceptance remains pending.

- [Redis Software terminology](https://redis.io/docs/latest/operate/rs/references/terminology/)
- [Set up a new cluster](https://redis.io/docs/latest/operate/rs/clusters/new-cluster-setup/)
- [Quorum nodes](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Replica high availability](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Proxy policy](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/)
- [OSS Cluster API](https://redis.io/docs/latest/operate/rs/clusters/optimize/oss-cluster-api/)
- [Active-Active databases](https://redis.io/docs/latest/operate/rs/databases/active-active/)
- [Active-Active application failover](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/app-failover-active-active/)
- [Redis CLI](https://redis.io/docs/latest/develop/tools/cli/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
- [Redis Software REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/)
- [Database shards REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/shards/)
- [Proxy REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/proxies/)
- [SET command](https://redis.io/docs/latest/commands/set/)
- [TTL command](https://redis.io/docs/latest/commands/ttl/)
- [INFO command](https://redis.io/docs/latest/commands/info/)

------------------------------------------------------------------------

## Next Chapter

[Chapter 02 — Connecting to Redis Enterprise: Clients, Endpoints, TLS & Connection Management](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md)

Chapter 02 will go deeper into:

-   database endpoints
-   `redis-cli`
-   authentication
-   TLS
-   connection strings
-   client libraries
-   connection pooling
-   timeouts
-   retries
-   health checks
-   Kubernetes connectivity
-   DNS
-   connection troubleshooting
-   production client configuration
