# Chapter 10 — Architecture Inspection & Foundation Acceptance Lab

[← Previous · 09](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 11 →](11-ttl-expiration-cache-freshness-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Production Foundation Acceptance\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers,
Developers\
**Lab type:** End-to-end architecture inspection, topology mapping,
endpoint validation, shard/replica analysis, key-distribution review,
failure tabletop, troubleshooting, and production readiness acceptance\
**Review scope (2026-12-22):** Self-managed Redis Software standard database; optional live exercises use a dedicated TLS-enabled standard proxy test database with OSS Cluster API disabled and standard 16K hashing. Exact product/engine release, permissions, placement and feature compatibility require live verification. The offline scorecard and tabletop exercises do not certify any real environment.

------------------------------------------------------------------------

## 1. Objective

This chapter is the acceptance project for:

**Part 1 --- Foundations & Architecture**

It combines the concepts from Chapters 01--09 into one operational
exercise.

You will not simply answer:

``` text
Is Redis running?
```

You will build enough evidence to answer:

``` text
What cluster am I connected to?
Which databases exist?
How do applications connect?
Where are the shards?
Where are the replicas?
Where are the proxies?
Are failure domains safe?
How are keys distributed?
Is replication healthy?
What happens if a node fails?
Can I inspect the platform through UI, rladmin, and REST API?
Is the current architecture ready for production operations?
```

The output of this lab should be a reusable Redis Enterprise
architecture baseline.

The lab integrates the corrected content from Chapters 01–09. Complete the offline scorecard, design review and tabletop models first; optional live inspection/write exercises require their own approved test environment. A successful offline review is a documentation/learning result, not a production architecture sign-off.

------------------------------------------------------------------------

## 2. Chapters Validated

This project validates knowledge from:

``` text
01 Redis Enterprise Fundamentals & Architecture
02 Connecting to Redis Enterprise
03 Redis Data Types, Key Design & Memory-Aware Data Modeling
04 Redis Commands, Command Semantics & Safe Operations
05 Redis Enterprise Databases, Endpoints & Configuration
06 Redis Enterprise Nodes, Shards, Proxies & Placement
07 Hash Slots, Key Distribution & Sharding Internals
08 Replication Architecture & Primary/Replica Behavior
09 Redis Enterprise Administration Interfaces
```

Use the corresponding implementation and safety patterns from [Chapter 01](01-redis-enterprise-fundamentals-architecture.md), [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 03](03-redis-data-types-key-design-memory-aware-data-modeling.md), [Chapter 04](04-redis-commands-command-semantics-safe-operations.md), [Chapter 05](05-redis-enterprise-databases-endpoints-configuration.md), [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md), [Chapter 07](07-hash-slots-key-distribution-sharding-internals.md), [Chapter 08](08-replication-architecture-primary-replica-behavior.md) and [Chapter 09](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md). Distinguish structural/static review, offline exercises, actual live evidence and production approval.

------------------------------------------------------------------------

## 3. Acceptance Deliverables

By the end, produce:

``` text
1. Cluster inventory
2. Node inventory
3. Database inventory
4. Endpoint/connectivity record
5. Shard topology
6. Primary/replica map
7. Proxy map
8. Failure-domain map
9. Key-design review
10. Hash-tag/distribution review
11. Command-safety review
12. Configuration baseline
13. Management-interface validation
14. Capacity observations
15. Failure-impact matrix
16. Troubleshooting evidence
17. Architecture diagram
18. Production readiness scorecard
19. Open-risk register
20. Acceptance decision
```

For each deliverable record assessed scope, UTC timestamp, product/engine version, evidence source, verifier, result (pass/partial/fail/unknown/not applicable), open risk, owner and next action. Store only approved, redacted projections. Separate offline synthetic observations from live records; never use fictitious evidence to satisfy an actual acceptance gate.

------------------------------------------------------------------------

## 4. Lab Safety Rules

**Offline-first:** complete the concepts, synthetic scorecard and tabletop scenarios without a cluster. Optional live execution requires explicit owner approval of a dedicated disposable TLS-enabled standard Redis Software test database (not production, Active-Active, custom/legacy hashing or OSS Cluster API). Use separate approved management/OS and data-plane identities with least privilege. Validate exact cluster, database UID, endpoint, port, trust and product/engine version before proceeding.

All writes are bounded synthetic examples with a random per-run namespace, NX and expiration for strings, bounded one-key scripts for collection creation/counter updates on supported Redis 7+ engines, and a confirmed creation manifest. Verify scripting and command ACL/version support first; if unavailable, skip the scripting exercises rather than changing the cluster or privileges. No destructive administrative action is required. Never run FLUSHALL, FLUSHDB, KEYS *, unbounded scans, forced failover, node termination, shard-count changes, disabled replication, or TLS bypass. Production inspection, if separately authorized, is read-only and outside this write lab. All failure and latency scenarios are tabletop; no load generation or real fault injection.

------------------------------------------------------------------------

# Phase 1 --- Environment Identification

## 5. Record the Environment

Create:

``` text
Environment:
Cluster name:
Platform/version:
Region/data center:
Owner:
Business service:
Date:
Operator:
Change/assessment ticket:
```

The first operational rule is:

> Know exactly which Redis environment you are inspecting.

Record platform release and DB Redis engine separately, verified management FQDN and cluster name/UID where exposed, targeted BDB numeric UID/name, data endpoint, approved scope, test-only authorization and required failure model. Do not infer environment from a hostname substring. Compare against independently approved inventory.

------------------------------------------------------------------------

## 6. Validate Management Endpoint

Record:

``` text
Cluster Manager endpoint:
DNS name:
Port:
TLS enabled:
Certificate issuer:
Certificate expiration:
Authentication method:
```

Do not store passwords in the document.

Default UI is HTTPS 8443 and secure REST API HTTPS 9443; ports are configurable and distinct from the Redis data endpoint. Verify CA chain and SAN/hostname; use the approved FQDN and ports. Do not use insecure API port 8080, unverified browser exceptions, or application credentials for management authentication. See Chapter 09.

------------------------------------------------------------------------

# Phase 2 --- Cluster Inspection

## 7. Cluster Manager UI

Open the Cluster Manager UI.

Record:

``` text
Cluster health:
Node count:
Database count:
Current alerts:
License/status indicators:
Recent warnings:
```

Take screenshots only if organizational policy permits them and they do
not expose secrets.

Use an authorized read-only management identity. Include current/active tasks, aggregate vs database-level status and UTC observation time. Cluster status is not proof of quorum or service correctness; capture actual membership, alerts and app metrics separately.

------------------------------------------------------------------------

## 8. `rladmin status`

Run:

``` bash
rladmin status
```

Record:

``` text
Nodes:
Databases:
Shards:
Warnings:
```

Compare with the UI.

Expected:

``` text
UI and CLI describe the same logical cluster state.
```

Run only on an authorized Redis Software management node through controlled OS access; rladmin is privileged, not a read-only API role. Check command exit status and compare timestamps; a changing topology can produce legitimate differences between snapshots. Use supported scoped status commands for specific inventories.

------------------------------------------------------------------------

## 9. Cluster Information

Where supported:

``` bash
rladmin info cluster
```

Record relevant cluster information.

Do not build automation around output fields until verified for the
deployed release.

Capture configuration, not an assumption of health. Check rack-awareness, replica HA settings and applicable grace/cooldown against actual status, release and observed alerts. Do not paste raw cluster configuration into shared evidence.

------------------------------------------------------------------------

# Phase 3 --- Node Inventory

## 10. Inspect Nodes

Use status and configuration separately from the authorized management node:

``` bash
rladmin status nodes
rladmin info node
```

| Node UID | Status | Real failure domain | Quorum/voting role | Data eligible? | CPU / RAM / provisional RAM | Evidence time |
| --- | --- | --- | --- | --- | --- | --- |
| — | unknown | unknown | unknown | unknown | unknown | — |

Record only approved fields; distinguish quorum-only nodes (no data shards/endpoints) from data nodes, provisioned CPU/RAM from current utilization, and provisional memory eligible for placement. Use current infrastructure inventory and supported metrics. Record unknowns rather than manufacturing values.

------------------------------------------------------------------------

## 11. Node Questions

Answer:

``` text
Are all nodes healthy?
Are nodes distributed across expected failure domains?
Are node capacities consistent?
Are there known maintenance conditions?
Is any node under unusual pressure?
```

Check whether a majority of voting nodes survives the intended node/domain failure, not simply whether replicas are separate. Validate physical domain labels (case-insensitive rack IDs), configured rack awareness, endpoint reachability, resource eligibility and observed pressure. A quorum-only node is not spare shard capacity.

------------------------------------------------------------------------

# Phase 4 --- Database Inventory

## 12. Inspect Databases

Use the supported status and configuration views on the authorized management node:

``` bash
rladmin status databases
```

For the independently confirmed test database, enter its positive numeric UID:

``` bash
if read -r -p "Confirmed test database UID: " DB_UID &&
   [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info db "db:$DB_UID"
else
  unset DB_UID
  echo "Invalid or unconfirmed database UID; stop" >&2
fi
```

| Database UID/name | Status | Configured quota (bytes) | Primary count | Replication | Data endpoint (redacted) |
| --- | --- | --- | --- | --- | --- |
| — | unknown | unknown | unknown | unknown | — |

SHARDS in database status counts primaries, not total processes. Configuration and lifecycle status are not app availability or replica readiness. Use scoped queries where possible; distinguish the cluster-wide list from target details. Memory quota includes primary and replica allocation when replication is enabled; do not mistake this for actual used dataset memory.

------------------------------------------------------------------------

## 13. Ownership Inventory

Extend:

  Database   Environment   Application   Owner   Criticality
  ---------- ------------- ------------- ------- -------------
                                                 
                                                 

Every production database should have an owner.

Unknown ownership is an operational risk.

Business ownership, retention and criticality may not be available through Redis itself. Join with approved ownership/service catalog using exact cluster + UID; avoid guessing from a database name. Include app/data owner, DBRE contact, source of truth, cache reconstructibility, RPO/RTO and retirement/retention policy. Unknown owner is a readiness gap.

------------------------------------------------------------------------

# Phase 5 --- Endpoint Validation

## 14. Select Target Database

Select one independently confirmed dedicated disposable, TLS-enabled standard-proxy Redis Software test database. Confirm UID/name, platform/engine version (Redis engine 7.0+ for the optional bounded scripting exercises), correct data endpoint/port, CA and any mTLS cert/key, standard 16K policy, OSS Cluster API disabled, ACL role and authorized commands. Skip live exercises if prerequisites are not independently verified. The management endpoint and authentication are separate.

In a **fresh data-plane Bash shell**, follow [Chapter 02, Section 38](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables) exactly to define redis_cli (raw replies and nonzero Redis errors) and verify_tls. Replace example connection parameters and establish trusted CA material via an approved source; use no plaintext fallback or password on a command line. Clear secrets at the end. Keep the same approved session for every synthetic exercise and cleanup.

------------------------------------------------------------------------

## 15. DNS Test

Only after configuring the approved endpoint variables from Chapter 02:

``` bash
dig "$REDIS_HOST"
```

Compare answers to the expected endpoint/network context; successful DNS resolution does not prove endpoint binding or TLS identity. Record resolver and timestamp; do not probe unrelated hosts. If DNS tool is unavailable, use the corresponding authorized platform resolver check.

------------------------------------------------------------------------

## 16. TCP Test

From the approved client network, test only the confirmed data port:

``` bash
nc -vz -w 5 "$REDIS_HOST" "$REDIS_PORT"
```

This tests TCP reachability, not Redis protocol/authentication, TLS or latency SLO. Use equivalent bounded tooling where netcat options differ by platform; don't scan random ports or use a management port instead.

------------------------------------------------------------------------

## 17. TLS Test

Verify the exact endpoint chain, hostname and TLS configuration using the Chapter 02 helper, which includes hostname verification, trusted CA, SNI, verification error handling and optional mTLS:

``` bash
verify_tls
```

Stop on failure; do not use --insecure, skip hostname validation or send credentials to a listener that has not been verified. Inspect the actual presented leaf's SAN, expiration and issuer (not merely the CA bundle). Record result and timestamp, no private key or password.

------------------------------------------------------------------------

## 18. Redis Client Test

Only after the target identity and TLS verification succeed:

``` bash
verify_tls && redis_cli PING
```

Expected successful authentication and PONG under the allowed test identity; check exit status and exact reply. PING is a connectivity/protocol test, not proof that CRUD, TLS identity (without the separate verification), replication, application retries or latency SLO are correct. Stop if unsuccessful; do not retry invalid credentials or connect directly to internal shard addresses.

------------------------------------------------------------------------

# Phase 6 --- Basic Data-Plane Validation

## 19. Create Lab Namespace

Use a unique, randomly generated run prefix, exclusive dedicated test database and explicit write approval. The following helper follows Chapter 07's run-scoped confirmation pattern. Start only after Section 18 passes, in the same data-plane shell; verify target identity with the owner and ensure the engine and ACL permit the limited commands. Do not turn scripting on or grant broad ACL permissions to run an optional exercise.

``` bash
LAB_WRITES_APPROVED=no
RUN_ID=""
LAB_PREFIX=""
LAB_CONNECTION=""
LAB_KEYS=()

lab_init() {
  local confirm pong
  [[ -z "$RUN_ID" ]] || { echo "Run already initialized" >&2; return 1; }
  type redis_cli verify_tls >/dev/null 2>&1 || return 1
  verify_tls >/dev/null || return 1
  pong=$(redis_cli PING) || return 1
  [[ "$pong" == PONG ]] || return 1
  read -r -p "Approved disposable TLS standard-proxy test DB? Type YES: " confirm ||
    return 1
  [[ "$confirm" == YES ]] || return 1
  RUN_ID=$(python3 -c 'import secrets; print(secrets.token_hex(16))') || return 1
  [[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || return 1
  LAB_PREFIX="tutorial:chapter10:$RUN_ID"
  LAB_CONNECTION=$(declare -p REDIS_ARGS) || return 1
  LAB_WRITES_APPROVED=yes
}

lab_scope() {
  local current
  [[ "$LAB_WRITES_APPROVED" == yes &&
     "$RUN_ID" =~ ^[0-9a-f]{32}$ &&
     "$LAB_PREFIX" == "tutorial:chapter10:$RUN_ID" &&
     "$1" == "$LAB_PREFIX:"* ]] || return 1
  current=$(declare -p REDIS_ARGS) || return 1
  [[ "$current" == "$LAB_CONNECTION" ]]
}

lab_owned() {
  local key
  lab_scope "$1" || return 1
  for key in "${LAB_KEYS[@]}"; do
    [[ "$key" == "$1" ]] && return 0
  done
  return 1
}

lab_expect() {
  local expected=$1 result
  shift
  result=$(redis_cli "$@") || return 1
  [[ "$result" == "$expected" ]] ||
    { echo "Unexpected reply; stop and reconcile" >&2; return 1; }
  printf '%s\n' "$result"
}

lab_ttl() {
  local ttl
  lab_owned "$1" || return 1
  ttl=$(redis_cli TTL "$1") || return 1
  [[ "$ttl" =~ ^[0-9]+$ && "$ttl" -gt 0 && "$ttl" -le 1800 ]] ||
    { echo "Missing/expired/unexpected TTL; stop" >&2; return 1; }
  printf '%s\n' "$ttl"
}

lab_new_string() {
  local key=$1 value=$2 reply
  lab_scope "$key" || return 1
  if lab_owned "$key"; then echo "Key already registered; stop" >&2; return 1; fi
  reply=$(redis_cli SET "$key" "$value" NX EX 1800) || return 1
  [[ "$reply" == OK ]] ||
    { echo "Creation not confirmed; stop" >&2; return 1; }
  LAB_KEYS+=("$key")
  lab_expect "$value" GET "$key" &&
  lab_ttl "$key"
}

# Fixed, bounded one-key exercise. Only two known collection types.
# Redis engine 7.0+ for redis.acl_check_cmd; verify support before use.
COLLECTION_SCRIPT='
local k = KEYS[1]
local kind = ARGV[1]
if kind ~= "hash" and kind ~= "zset" then
  return redis.error_reply("unsupported lab collection")
end
if not redis.acl_check_cmd("EXISTS", k)
   or not redis.acl_check_cmd("EXPIRE", k, 1800) then
  return redis.error_reply("lab ACL check failed")
end
if redis.call("EXISTS", k) ~= 0 then
  return redis.error_reply("lab key already exists")
end
local added
if kind == "hash" then
  if not redis.acl_check_cmd("HSET", k, "name", "Alice", "status", "active") then
    return redis.error_reply("lab ACL check failed")
  end
  added = redis.call("HSET", k, "name", "Alice", "status", "active")
else
  if not redis.acl_check_cmd("ZADD", k, 100, "user1", 200, "user2", 150, "user3") then
    return redis.error_reply("lab ACL check failed")
  end
  added = redis.call("ZADD", k, 100, "user1", 200, "user2", 150, "user3")
end
if redis.call("EXPIRE", k, 1800) ~= 1 then
  return redis.error_reply("lab TTL not set")
end
return added
'

lab_new_collection() {
  local expected=$1 key=$2 kind=$3 reply
  lab_scope "$key" || return 1
  if lab_owned "$key"; then echo "Key already registered; stop" >&2; return 1; fi
  case "$kind:$expected" in hash:2|zset:3) ;; *) return 1 ;; esac
  reply=$(redis_cli EVAL "$COLLECTION_SCRIPT" 1 "$key" "$kind") || {
    echo "Collection creation unconfirmed; stop and reconcile exact run key" >&2
    return 1
  }
  [[ "$reply" == "$expected" ]] || return 1
  LAB_KEYS+=("$key")
  lab_ttl "$key"
}

# Avoid recreating an expired counter through INCR/INCRBY.
COUNTER_SCRIPT='
local k = KEYS[1]
if redis.call("TTL", k) <= 0 then
  return redis.error_reply("counter absent or no positive TTL")
end
if ARGV[1] == "1" then
  return redis.call("INCR", k)
elseif ARGV[1] == "9" then
  return redis.call("INCRBY", k, 9)
else
  return redis.error_reply("invalid lab increment")
end
'

lab_counter() {
  local expected=$1 key=$2 increment=$3
  lab_owned "$key" || return 1
  case "$increment:$expected" in 1:1|9:10) ;; *) return 1 ;; esac
  lab_expect "$expected" EVAL "$COUNTER_SCRIPT" 1 "$key" "$increment" &&
  lab_ttl "$key"
}

lab_init
```

The local write flag and namespace are safeguards, not RBAC. The same shell and endpoint must be retained, and no other writer may use this run prefix. Stop immediately on nonzero exit, wrong result, TTL expiry or an ambiguous reply. NX/EX creates the string atomically; the collection script declares its only key through KEYS and checks absence/ACL and applies expiry within one bounded server execution. Scripts are atomic with respect to interleaved commands but not rollback transactions: a server/runtime error can leave partial effects even after prechecks. If a collection creation is ambiguous or TTL verification fails, stop, preserve the exact synthetic key and reconcile with the authorized test owner; do not retry or delete an unconfirmed key blindly. Do not reuse an expired namespace. Redis Software command support, Lua and ACL behavior must be verified on the installed engine before the optional exercise; the shell guards can be tested offline, Lua server behavior remains live acceptance.

------------------------------------------------------------------------

## 20. String Test

After successful initialization, create a single unique string with NX and a 30-minute expiry:

``` bash
lab_new_string "$LAB_PREFIX:string" foundation-acceptance
```

Expected: OK confirmed internally, value foundation-acceptance and positive TTL of at most 1800 seconds. TTL -1 means no expiry; -2 means absent. The helper only claims ownership after the successful creation reply. Record exact observed values rather than assuming all tests pass.

------------------------------------------------------------------------

## 21. Hash Test

If the approved release supports the bounded Lua helper in Section 19, create a tiny hash and inspect only known fields:

``` bash
lab_new_collection 2 "$LAB_PREFIX:user:1001" hash &&
lab_expect hash TYPE "$LAB_PREFIX:user:1001" &&
lab_expect Alice HGET "$LAB_PREFIX:user:1001" name &&
lab_expect active HGET "$LAB_PREFIX:user:1001" status &&
lab_ttl "$LAB_PREFIX:user:1001"
```

Expected two fields, the synthetic values and key-level expiration. This does not imply a TTL on each field. If scripting support is unavailable, mark the collection experiment deferred; do not bypass the ownership/expiry protections.

------------------------------------------------------------------------

## 22. Counter Test

Create an expiring counter then issue the bounded native INCR and INCRBY operations inside the one-key TTL-checking script, so an expired key isn't recreated between a client-side existence check and increment.

``` bash
lab_new_string "$LAB_PREFIX:counter" 0 &&
lab_counter 1 "$LAB_PREFIX:counter" 1 &&
lab_counter 10 "$LAB_PREFIX:counter" 9 &&
lab_expect 10 GET "$LAB_PREFIX:counter" &&
lab_ttl "$LAB_PREFIX:counter"
```

Expected increments 1 then 10, final value 10 and remaining key TTL. If either command response is ambiguous, do not retry the increment. This script has no deduplication or cross-client idempotency guarantee; the lab is a tiny exclusive run.

------------------------------------------------------------------------

## 23. Sorted Set Test

Create three sorted-set members with the one-key collection script; validate the bounded result under the supported engine (ZRANGE REV available since Redis 6.2).

``` bash
lab_new_collection 3 "$LAB_PREFIX:leaderboard" zset &&
lab_expect zset TYPE "$LAB_PREFIX:leaderboard" &&
lab_expect 3 ZCARD "$LAB_PREFIX:leaderboard" &&
lab_expect $'user2\n200\nuser3\n150\nuser1\n100' \
  ZRANGE "$LAB_PREFIX:leaderboard" 0 2 REV WITHSCORES &&
lab_ttl "$LAB_PREFIX:leaderboard"
```

Expected descending order: user2 200, user3 150, user1 100. The expected raw RESP2 CLI rendering is specific to this bounded fixture. Verify against the actual client; if it differs, stop and investigate. Do not enumerate an unbounded leaderboard.

------------------------------------------------------------------------

# Phase 7 --- Key Design Review

## 24. Review Naming

Evaluate:

``` text
service ownership
entity
identifier
purpose
versioning
tenant dimension
TTL policy
hash tags
```

Example:

``` text
checkout:cart:{customer:1001}
```

Questions:

``` text
Who owns it?
Why does it need a hash tag?
What is the maximum size?
What is the TTL?
What happens on schema change?
```

Use one non-empty hash tag only when required by operation semantics. Avoid direct customer identifiers, PHI, secrets and arbitrary brace injection in key names. Document encoding, tenant cardinality, expiry ownership, bounded size, cross-slot requirements and migration of schema changes.

------------------------------------------------------------------------

## 25. Memory Inspection

Inspect only successfully created, positively scoped keys, before expiry:

``` bash
for key in "${LAB_KEYS[@]}"; do
  lab_owned "$key" && lab_ttl "$key" &&
    redis_cli TYPE "$key" &&
    redis_cli MEMORY USAGE "$key" || break
done
```

MEMORY USAGE gives a byte estimate of allocation including overhead; nested collection estimates depend on sampling, encoding and implementation. The tiny fixtures are not production sizing data. Record type, memory bytes and observed TTL for each key, and mark skipped/failed inspection as unknown. Never scan arbitrary production keys or use exhaustive sampling just to estimate memory.

------------------------------------------------------------------------

# Phase 8 --- Command Safety Review

## 26. Safe Discovery

The run manifest is the authority for which keys may be inspected or removed. A bounded incremental SCAN exercise is optional, not needed to clean up. It is permitted only on the disposable standard proxy database, with the exact run-specific prefix. COUNT is a hint, MATCH filters results but not traversal cost, duplicates/empty pages can occur and results are not a consistent snapshot. In OSS Cluster API mode, scanning a single node/proxy may not cover the whole database; this lab deliberately excludes that mode.

``` bash
lab_scan() {
  local cursor=0 page reply next
  lab_scope "$LAB_PREFIX:scan-guard" || return 1
  for ((page=1; page<=20; page++)); do
    reply=$(redis_cli SCAN "$cursor" MATCH "$LAB_PREFIX:*" COUNT 10) ||
      return 1
    next=$(printf '%s\n' "$reply" | head -n 1)
    [[ "$next" =~ ^[0-9]+$ ]] || return 1
    printf '%s\n' "$reply" | tail -n +2
    cursor="$next"
    if [[ "$cursor" == 0 ]]; then
      echo "Scan complete (not ownership evidence)"
      return 0
    fi
    sleep 0.1
  done
  echo "Scan incomplete at page budget; no deletion implied" >&2
  return 1
}
lab_scan
```

If the operation stops or errors, report incomplete. Do not run KEYS, broad scans or wildcard deletes. Do not use SCAN findings as ownership evidence: another writer, expired/reused keys or concurrent topology changes can invalidate that inference.

------------------------------------------------------------------------

## 27. Safe Deletion Review

DEL removes a key synchronously from the keyspace and can perform costly freeing work for large values; UNLINK removes it from the keyspace and defers freeing work when applicable. Neither is a blanket performance guarantee or a wildcard operation. Plan a separately approved production deletion with ownership, retention, bounded batching, rate and recovery safeguards. This lab delays deletion until exact confirmed-manifest cleanup (Section 90); do not delete a key now and recreate it just to demonstrate semantics.

------------------------------------------------------------------------

## 28. Conditional Write Test

Use one new, uniquely scoped synthetic key. A second conditional creation must not replace the existing nonempty value. Complete promptly and stop if a TTL has expired.

``` bash
lab_new_string "$LAB_PREFIX:nx-test" first &&
lab_owned "$LAB_PREFIX:nx-test" &&
lab_ttl "$LAB_PREFIX:nx-test" &&
lab_expect "" SET "$LAB_PREFIX:nx-test" second NX EX 1800 &&
lab_expect first GET "$LAB_PREFIX:nx-test" &&
lab_ttl "$LAB_PREFIX:nx-test"
```

For the raw CLI, a null reply from the rejected NX condition is captured as empty output (with successful process status); it is not OK. If it returns OK or the key disappears, stop and reconcile; the exclusive run prefix and existing manifest still bound cleanup. The conditional no-op does not reset TTL. This is **not** a distributed-lock implementation; don't use this sample as one.

------------------------------------------------------------------------

# Phase 9 --- Shard Topology

## 29. Inspect Shards

Use the supported read-only status command rather than unsupported `rladmin info shard`. Run in the distinct management-node shell from Section 12, never on the application data connection.

``` bash
if [[ "${DB_UID:-}" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status shards db "db:$DB_UID"
else
  echo "Missing/invalid database UID; no command run" >&2
fi
```

| Database UID | Shard UID | Role | Node UID | Slot range | Status/time |
| --- | --- | --- | --- | --- | --- |
| — | — | unknown | — | unknown | unknown |

Master/slave are legacy output names for primary/replica. Separate primary and replica process counts; capture current role, slot ownership and report timestamp. Use the actual hash policy/slot range, not an assumed equal map. Compare with Chapter 06 and supported current management state.

------------------------------------------------------------------------

## 30. Target Database Map

For the target database:

``` text
P1 -> Node ?
R1 -> Node ?

P2 -> Node ?
R2 -> Node ?
```

Create a full mapping.

For stable topology, group rows by database UID + assigned slot range; verify unique shard UIDs, one primary per expected partition and no primary slot gaps/overlap under actual policy. Compare against expected configured primary count. In migrating/trimming state or when rows are missing, mark unknown and obtain a fresh snapshot after stabilization. A matching slot range is candidate pairing, not proof of synchronization. Never pair by adjacent UIDs.

------------------------------------------------------------------------

# Phase 10 --- Proxy Topology

## 31. Inspect Proxies

From the authorized management node use the endpoint status and proxy configuration views:

``` bash
if [[ "${DB_UID:-}" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status endpoints db "db:$DB_UID" &&
  rladmin info proxy all
else
  echo "Missing/invalid database UID; no command run" >&2
fi
```

| Endpoint | Proxy UID/node | Binding/policy | Current monitored health | Evidence |
| --- | --- | --- | --- | --- |
| — | — | unknown | unknown | — |

Verify the database binding and policy; cluster-wide proxy info describes configuration, not proof that each proxy serves the target DB or is healthy. Use supported per-proxy metrics and application reachability. Do not change binding or placement.

------------------------------------------------------------------------

## 32. Request Path

Document:

``` text
Client
  |
  v
Database Endpoint
  |
  v
Proxy / routing layer
  |
  v
Primary shard
```

Add actual node/shard names from your environment where appropriate.

Standard proxy mode usually gives applications a logical database endpoint; proxies route to the responsible primaries. With OSS Cluster API, a compatible cluster-aware client discovers advertised proxy endpoints, validates TLS on each and handles redirections; that mode is outside this write lab. Do not connect to internal shard IPs or assume the DNS response is the entire routing map. Add zone, node and endpoint binding data and separately draw management path.

------------------------------------------------------------------------

# Phase 11 --- Replication Validation

## 33. Pair Primary and Replica

Build:

  Pair    Primary Node   Replica Node   Same Node?
  ------- -------------- -------------- ------------
  P1/R1                                 
  P2/R2                                 

Expected for node-level HA:

``` text
Same Node? No
```

For a normal replication-enabled Redis Software database, expect one healthy replica per primary on a different node. Pair via confirmed database UID and stable slot ownership, not process-name ordering. Check current synchronization, report freshness, coverage and readiness separately. Nonreplicated caches need a documented exception, accepted rebuild/RPO/RTO and a tailored assessment; do not mark a missing required replica as N/A.

------------------------------------------------------------------------

## 34. Failure-Domain Validation

Build:

  Pair   Primary Domain   Replica Domain   Same Domain?   Risk
  ------ ---------------- ---------------- -------------- ------
                                                          
                                                          

Document exceptions.

Do not silently accept unsafe placement.

Verify real domain mapping/rack-awareness at cluster, node and database levels; rack IDs are case-insensitive. Assess loss of one required domain against voting majority, eligible surviving primary/replica copies, endpoint placement and survivor/provisional capacity. A quorum-only member votes but hosts no data or endpoints. Distinct nodes or a different rack label alone does not prove zone-level HA. See Chapter 08's offline failure model.

------------------------------------------------------------------------

## 35. Replication Health

Record:

``` text
Replication enabled:
Expected replicas:
Healthy replicas:
Synchronization in progress:
Replication warning:
Recent failover:
```

Exact metrics depend on release.

Capture actual database replication and cluster/database replica HA configuration (separate settings), expected and ready replica pairs, local link/sync state, per-shard lag/progress evidence with units and freshness, grace/cooldown, recent failover and eligibility for recreating a replica. Do not infer synchronization from active/OK or from Replica Of/CRDT cross-instance lag metrics. Default local replication is asynchronous; acknowledged writes can be lost in some failure scenarios. WAIT/WAITAOF are supported acknowledgment controls, not unconditional durability. Separate service recovery, full replica restoration and backup/restore evidence.

------------------------------------------------------------------------

# Phase 12 --- Hash Slot and Distribution Review

## 36. Create Tagged Keys

After the previous run prerequisites pass, create four distinct keys with one effective run-specific tag per related group:

``` bash
lab_new_string "$LAB_PREFIX:profile:{$RUN_ID:1001}" profile &&
lab_new_string "$LAB_PREFIX:cart:{$RUN_ID:1001}" cart &&
lab_new_string "$LAB_PREFIX:session:{$RUN_ID:1001}" session &&
lab_new_string "$LAB_PREFIX:profile:{$RUN_ID:1002}" profile
```

All three keys in the first group share tag RUN_ID:1001. They are expected to map to the same slot under standard 16K policy. A different effective tag may still collide; do not assume it must use a different shard. No cross-slot write or slot-policy change is necessary. Use the offline CRC16-XMODEM implementation from Chapter 07; do not enable OSS Cluster API merely to run CLUSTER KEYSLOT (not available in normal proxy mode). Map predicted slot to actual supported management owner if the current hash policy is confirmed.

------------------------------------------------------------------------

## 37. Explain the Design

Document:

``` text
Hash tag: 1001
Reason for co-location:
Multi-key requirement:
Expected keys per tag:
Expected traffic per tag:
Largest possible tenant:
```

If no co-location requirement exists, braces may not be justified.

Use the exact effective tag bytes including the run ID for this exercise. Slot identity is not primary process ID, and a slot's owning primary can change. A shared tag can support same-slot operations but does not make multiple sequential commands globally atomic; proxy fan-out behavior, Active-Active and OSS Cluster API constraints differ. Document business need, largest tenant, cardinality, load/memory per tag, and recovery/deletion behavior.

------------------------------------------------------------------------

## 38. Identify Bad Pattern

Review:

``` text
cache:{global}:user:1
cache:{global}:user:2
cache:{global}:user:3
```

Explain:

``` text
All keys share one hash tag.
This intentionally concentrates them into one logical slot.
Adding shards alone does not correct that design.
```

This is illustrative only; never create millions of keys to demonstrate a hotspot. If all relevant load shares one tag, additional shards can move the slot but cannot divide it. Review access patterns, locality and an explicit migration strategy before changing key schema; do not change a live database hash policy to work around skew.

------------------------------------------------------------------------

# Phase 13 --- Shard Distribution Baseline

## 39. Collect Per-Shard Metrics

Where available:

  Shard   Node     Keys   Memory   Ops/sec   CPU   Network   Latency
  ------- ------ ------ -------- --------- ----- --------- ---------
                                                           
                                                           

Collect per-primary shard metrics in comparable windows with units (used memory bytes/GiB, operations/s, CPU definition, network bytes/s, p95/p99 ms and sample time/count). Keep replica metrics, migration/recovery and node/proxy resources in distinct rows. Use supported exporter names for the actual release. Missing values are unknown, not zero.

------------------------------------------------------------------------

## 40. Analyze Skew

Identify:

``` text
highest CPU shard
highest memory shard
highest ops shard
highest network shard
largest latency outlier
```

Then classify:

``` text
balanced
data skew
workload skew
hot key suspected
hot partition suspected
unknown
```

Quantify maximum/minimum or maximum/mean only for comparable data and nonzero denominator; do not sum percentiles or average heterogeneous shard CPU to claim safety. Distinguish byte/memory skew, request/CPU/network pressure, expensive requests, and actual app SLO. Key count or slot count equality alone does not indicate balance. Do not run expensive scans or diagnostic instrumentation during saturation.

------------------------------------------------------------------------

# Phase 14 --- Node Capacity Baseline

## 41. Node Resource Table

  ---------------------------------------------------------------------------------
  Node            CPU            CPU     Memory     Memory     Shards Network
             Capacity   Current/Peak   Capacity       Used            Observation
  -------- ---------- -------------- ---------- ---------- ---------- -------------
                                                                      

                                                                      
  ---------------------------------------------------------------------------------

Record allocatable/provisional per-node memory, shard/license limits, other hosted databases, replica and temporary synchronization/persistence overhead, node eligibility/rack policy and current vs peak load. Distinguish GiB from decimal GB; primary dataset size is not the configured replicated database quota. Capacity must satisfy the largest required primary/replica, not only aggregate free RAM.

------------------------------------------------------------------------

## 42. Capacity Questions

Answer:

``` text
Is one node significantly hotter?
Is one node carrying more memory?
Are shard counts uneven?
Is workload uneven despite equal shard count?
Is there enough headroom for one-node failure?
```

Do not infer HA capacity from cluster averages alone.

Compute for every relevant failed node/domain: which voters remain, which primary partitions retain a ready copy, reachable proxy endpoints, whether eligible separate-domain nodes have DRAM for replicas and can sustain peak work plus temporary recovery overhead. Quorum-only nodes cannot hold shards. Use Chapter 06's capacity formulas and Chapter 08's offline failure-impact model. Record blocked/unknown if placement cannot be demonstrated; not merely total cluster free RAM.

------------------------------------------------------------------------

# Phase 15 --- REST API Validation

## 43. Secure Lab Variables

Use a separate authorized management Bash session, not the data-plane shell. Follow [Chapter 05, Section 54](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety) to define TLS-only GET helper api_inspect with password prompt, scoped CA, approved API_HOST/API_PORT/API_USER/DB_UID, fixed resource allowlist, HTTP 200 and schema/identity checks, projections and no insecure fallback or raw payloads. Confirm endpoint/FQDN, exact cluster/database identity and scoped read role; never export a management password or use it for Redis data ACL. Section 44 must verify the cluster name before remaining calls.

------------------------------------------------------------------------

## 44. Cluster API

``` bash
api_inspect cluster
```

Compare projected name/rack_aware with approved management cluster identity, UI and actual domain settings. Stop if wrong, missing or unknown; no raw output capture. Record only the authorized safe fields.

------------------------------------------------------------------------

## 45. Database API

``` bash
api_inspect databases &&
api_inspect database
```

Confirm exact BDB UID/name and projected configuration. Verify fields, types and current status; errors or mismatched UID stop the lab. Chapter 09's protected local baseline capture is optional for a narrower typed projection; it does not store raw API payloads.

------------------------------------------------------------------------

## 46. Node API

``` bash
api_inspect nodes
```

Compare projections with authorized node status and real domain mapping. If role cannot view cluster-wide resources or a field is unavailable, record unknown/restricted; never increase privileges merely to obtain a passing score.

------------------------------------------------------------------------

## 47. Shard API

``` bash
api_inspect shards
```

The shared helper filters cluster rows by confirmed BDB UID and projects role/assigned slots/node/status/report timestamp. Validate freshness, pair and slot coverage. A projected status is not evidence of synchronization; use supported sync metrics and state.

------------------------------------------------------------------------

## 48. Proxy API

``` bash
api_inspect proxies
```

Join allowed UID/thread configuration with endpoint bindings and observed proxy metrics. Compare with UI and rladmin; differing snapshots or missing fields require investigation. No raw bodies, mutable requests or credential-bearing archives. When finished, clear management variables and helper as documented in Chapter 05:

``` bash
unset API_HOST API_PORT API_CA API_USER DB_UID
unset -f api_inspect
```

------------------------------------------------------------------------

# Phase 16 --- Configuration Baseline

## 49. Database Baseline

For each important database record:

``` text
Name:
ID:
Owner:
Endpoint:
TLS:
Authentication:
Memory limit:
Eviction policy:
Primary shards:
Replication:
Persistence:
Backup:
Criticality:
RPO:
RTO:
```

Some topics such as persistence and backup will be developed deeply
later; capture current state now.

Include platform/engine version, database mode and hashing policy, OSS Cluster API flag, primary count and per-shard placement, replica HA cluster/database policies, current synchronization and role, backup completeness/recovery test and business RPO/RTO by failure model. Separate actual configuration, observed health, approved intended settings and owner; record UTC time, units and supporting redacted source. No secret values or raw API response.

------------------------------------------------------------------------

## 50. Baseline as Code-Friendly Data

Example synthetic baseline (a local teaching fixture, not an API response or executable deployment configuration):

``` yaml
environment: test
cluster: synthetic-test-cluster
database_uid: 17
database_name: synthetic-cache
owner: example-platform-team
memory_size_bytes: 42949672960
primary_shards: 4
replication: true
tls_required: true
source: synthetic
observation_status: offline-only
evidence_time_utc: null
```

The byte quantity is 40 GiB. Replication/tls values are simulated intended settings; no live verification is implied. In real controlled records, include approved scope, timestamp, exact version, normalized units/types, independently observed state and redacted evidence IDs. Unknown fields remain null or explicit unknown; never treat absent required values as safe. Use [Chapter 09](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md) typed drift planner to review actual/desired differences rather than applying the snapshot as configuration.

------------------------------------------------------------------------

# Phase 17 --- Failure Tabletop 1: Node Loss

## 51. Select One Node

Choose:

``` text
Node X
```

List:

``` text
primaries on Node X
replicas on Node X
proxies on Node X
databases affected
failure domain
```

Tabletop only; use the offline model from Chapter 08, not a live shutdown. Include voting membership and eligibility, endpoint/proxy bindings, ready/unknown replica state, and headroom. Record the scenario boundary and assumptions.

------------------------------------------------------------------------

## 52. Predict Impact

Answer:

``` text
Which primary shards require HA transition?
Where are their replicas?
Which databases temporarily lose redundancy?
Are replicas in separate failure domains?
Can remaining nodes absorb workload?
What client symptoms may occur?
```

For N stable voting members, majority is floor(N/2)+1. Example 3 voters across three distinct zones can retain majority after loss of one node; an even four-node 2/2 domain placement loses quorum after either two-member domain fails even if each partition has a surviving data copy. Verify eligible survivors and capacity; a promotion candidate is not guaranteed failover. Validate endpoint and client SLO, then separately replica restoration and acknowledged-write reconciliation.

------------------------------------------------------------------------

# Phase 18 --- Failure Tabletop 2: Replica Loss

## 53. Scenario

``` text
Primary healthy
Replica unavailable
```

Classify:

``` text
Application availability: potentially healthy
HA state: degraded
```

Required operational response:

``` text
restore redundancy
```

Do not close based only on successful application traffic.

Check cluster-level and database-level replica HA, eligible separate-node/domain capacity, actual grace/cooldown and migration/sync status. A healthy app may run without a ready replica; do not close protection recovery or schedule unrelated maintenance until the risk is resolved or explicitly accepted and tracked. Never force a live failure to demonstrate the case.

------------------------------------------------------------------------

# Phase 19 --- Failure Tabletop 3: Hot Shard

## 54. Scenario

``` text
P1 CPU 92%
P2 CPU 30%
P3 CPU 28%
P4 CPU 31%
```

Investigation:

``` text
hot key
hash tags
tenant skew
big key
command mix
ops/sec
network
```

Do not automatically:

``` text
add nodes
```

Values are hypothetical, from a comparable per-primary interval. Investigate command cost, request response bytes, per-key/tenant access telemetry, hash policy, backlog and related node/proxy constraints. Additional nodes may not increase primary count or split a hot slot. Do not generate load or run global scans to reproduce the example.

------------------------------------------------------------------------

# Phase 20 --- Failure Tabletop 4: Endpoint Failure

## 55. Scenario

Application reports:

``` text
Redis connection timeout
```

Troubleshoot in layers:

``` text
1. DNS
2. TCP
3. TLS
4. authentication
5. authorization
6. endpoint/proxy
7. database
8. shards
9. client pool
```

Capture evidence at each layer.

Separate management endpoint health from data endpoint health. Verify actual approved name/port and chain/SAN first; don't bypass TLS, probe arbitrary ports or route directly to internal shard processes. Check pool queue/connection limits, cluster-aware redirects only where configured, and bounded timeout/retry budget. Treat ambiguous writes as reconciliation tasks.

------------------------------------------------------------------------

# Phase 21 --- Failure Tabletop 5: API Failure

## 56. Scenario

Automation receives:

``` text
503
```

Correct response:

``` text
capture status
capture sanitized body
check cluster management health
stop aggressive retries
use bounded backoff if retry is safe
confirm whether any change was applied
```

Incorrect response:

``` text
retry forever every 100 ms
```

The read-only GET path may be a bounded retry candidate after checking target/TLS and overload; for a possibly accepted mutation, HTTP 503/timeout does not establish rollback. Track action_uid where available, current configuration/status and event evidence, then replan under change approval. Do not replay a mutation automatically. See Chapter 09.

------------------------------------------------------------------------

# Phase 22 --- Failure Tabletop 6: Bad Key Design

## 57. Scenario

Application uses:

``` text
orders:{global}:<order-id>
```

for millions of orders.

Analysis:

``` text
low-cardinality hash tag
intentional slot concentration
possible hot partition
poor horizontal distribution
```

Remediation starts with key-design review.

No actual key creations needed. Evaluate customer/tag cardinality, required same-slot atomicity, hot-key/partition load and migration/correctness plan. Distinct tags can collide; don't switch a live hashing policy as a shortcut.

------------------------------------------------------------------------

# Phase 23 --- Failure Tabletop 7: Missing TTL

## 58. Scenario

A cache database continuously grows.

Inspection finds:

``` redis
TTL some-cache-key
```

returns:

``` text
-1
```

for a large population of cache keys.

Investigate:

``` text
application write path
TTL policy
invalidation
key ownership
memory growth
eviction behavior
```

Do not solve a lifecycle bug only by adding memory.

TTL -1 means the key exists without expiry; -2 means absent. Confirm application lifecycle policy and distinguish intentionally persistent state from cache keys that should expire. Use bounded approved telemetry, not broad keyspace traversal or indiscriminate expiry updates. Fix the producer/lifecycle contract with the owner.

------------------------------------------------------------------------

# Phase 24 --- Failure Tabletop 8: Unsafe Command

## 59. Scenario

Tabletop: an engineer proposes a full KEYS * on a large production database. Prefer already collected metrics/application telemetry and known-key samples; if authorized and justified, use a bounded, incremental SCAN cursor workflow with exact target pattern, page/time budget, appropriate rate/concurrency and awareness of topology/mode. COUNT is a hint, MATCH does not reduce the amount of traversal, SCAN may return duplicate/empty pages and isn't a snapshot. A complete cluster-aware inventory must address each appropriate shard under its deployed API mode. Stop on time budget or incident saturation. Do not run KEYS *, unbounded scans, or treat scan results as deletion authorization.

------------------------------------------------------------------------

# Phase 25 --- Troubleshooting Drill

## 60. Symptom

Assume:

``` text
Application p99 Redis latency increased from 3 ms to 120 ms.
```

Build an evidence-driven investigation.

This is synthetic p99 data for discussion, not actual benchmark output. Establish timestamp, baseline, change window, sample count, client-side latency definition, scope and SLO. Use approved read-only telemetry; do not generate 120 ms latency artificially.

------------------------------------------------------------------------

## 61. Step 1 --- Scope

Determine:

``` text
one application?
one database?
one endpoint?
all commands?
one shard?
one node?
```

Confirm affected cluster, database UID, endpoint, region/tenant scope and application owner. Identify traffic shape, particular commands/errors and whether client retries amplify demand. Redact keys and PHI.

------------------------------------------------------------------------

## 62. Step 2 --- Connectivity

Check:

``` text
DNS
TCP
TLS
connection errors
pool exhaustion
```

Follow the layered Chapter 02 checks with approved endpoint and TLS verification. Distinguish connection/pool wait from server command duration and response transfer. Stop on endpoint mismatch or certificate failure; do not disable verification.

------------------------------------------------------------------------

## 63. Step 3 --- Database

Check:

``` text
database status
memory
evictions
ops/sec
latency
```

Check configured memory quota and actual per-primary memory/eviction rate, TTL/read hit rates and errors in comparable time windows. Database lifecycle status/PING is not evidence of workload SLO or HA.

------------------------------------------------------------------------

## 64. Step 4 --- Shards

Check:

``` text
CPU per shard
memory per shard
ops per shard
network per shard
hot shard
replication state
```

Separate primary and replica roles with current slot map and scrape freshness. A high primary CPU or network outlier may not appear in node average. Look for recovery/replication and proxy constraints; don't treat a cross-instance lag metric as local replica lag.

------------------------------------------------------------------------

## 65. Step 5 --- Commands

Check:

``` text
command mix
expensive operations
large responses
blocking behavior
slow operations
```

Use aggregate command metrics and bounded SLOWLOG GET samples where supported and explicitly authorized; slowlog may contain sensitive arguments and excludes network/pool latency. Redact output, avoid MONITOR and expensive unbounded collection reads, and don't enable new high-overhead instrumentation during saturation.

------------------------------------------------------------------------

## 66. Step 6 --- Keys

Check:

``` text
hot keys
big keys
hash-tag concentration
tenant skew
missing TTL
```

Use approved redacted app telemetry and bounded known-candidate memory/TTL measurements. Distinguish size vs request frequency/cost, tenant/tag skew and expiry or retry amplification. Do not scan an entire production database or expose customer values.

------------------------------------------------------------------------

## 67. Step 7 --- Nodes

Check:

``` text
CPU
memory
network
shard density
recovery activity
```

Check per-role CPU, memory/quota/eligible placement, network and disk/persistence/sync pressure and proxy thread utilization. Compare with failure-domain headroom and current migrations; avoid adding hardware before finding the bottleneck.

------------------------------------------------------------------------

## 68. Step 8 --- Correlate

Build a timeline:

``` text
latency increase
traffic change
deployment
failover
maintenance
replication event
capacity event
```

Correlation is stronger than isolated snapshots.

Correlate UTC timestamps, versions, event logs, query/traffic and deployment history. Identify plausible causal links, not just coexistence; validate mitigation with comparable app p99/errors and full HA protection. Unknown data remains unknown.

------------------------------------------------------------------------

# Phase 26 --- Architecture Diagram

## 69. Required Diagram

Create a sanitized diagram showing separate management and data paths, voting membership, real node domains, endpoint/proxy binding, primary slot ownership, replica placement, monitoring and sync evidence. This is an illustrative three-voting-node, three-domain map (not a live topology):

``` text
Management user/API -> Cluster management -> voting N1(A), N2(B), N3(C)
Application -> verified data endpoint -> authorized proxy routing
                                    +-> P1 N1(A) -> R1 N2(B)
                                    +-> P2 N2(B) -> R2 N3(C)
                                    +-> P3 N3(C) -> R3 N1(A)
Monitoring -> database / node / shard / proxy metrics and events
```

A single-node loss can leave two of three voters, but service depends on current sync, viable copies, reachable proxies and resource capacity. Loss of one zone in this illustrative design is not proof of real service recovery. Add actual scope, timestamp, and unknowns for an observed diagram. Do not use raw internal IPs or customer identifiers in public evidence.

------------------------------------------------------------------------

# Phase 27 --- Architecture Risk Register

## 70. Risk Template

  ID   Risk   Evidence   Impact   Severity   Owner   Action
  ---- ------ ---------- -------- ---------- ------- --------
  R1                                                 
  R2                                                 

Examples:

``` text
replica same failure domain
unknown database owner
no TLS
no spare capacity
hot shard
global hash tag
missing TTL policy
no failover runbook
```

Include finding ID, exact observed/expected control, assessed scope and evidence/time, impact, severity, owner, remediation due date, current status, approved exception if any, and retest criteria. Treat missing live evidence as unknown rather than healthy. Critical findings and mandatory gates override a numeric readiness score.

------------------------------------------------------------------------

# Phase 28 --- Readiness Scorecard

## 71. Scoring

Use explicitly evidenced assessment statuses:

| Status | Points | Interpretation |
| --- | ---: | --- |
| pass | 2 | Meets the stated requirement with current evidence |
| partial | 1 | Some evidence/control exists; improvement required |
| fail | 0 | Requirement not met |
| unknown | 0 | Required evidence absent, stale, deferred or unverified |
| na | excluded | Nonmandatory area genuinely not applicable; documented rationale + reviewer approval required |

Percentage = 100 × earned points / (2 × applicable areas). Unknowns stay in the denominator, not silently excluded. Also record evidence coverage: evaluated pass/partial/fail rows divided by applicable areas. An offline synthetic assessment may be useful practice but does not count as actual live evidence.

**Mandatory gates** (marked M in Section 72) require pass for this replicated, TLS-enabled standard database reference design; unknown, partial, fail or N/A cannot be accepted. A deliberately different architecture (for example nonreplicated reconstructible cache) requires a separately approved control profile and risk decision, not simply removing a gate to raise the score. Unresolved critical findings, missing live validation or incomplete evidence prevent production acceptance regardless of score.

------------------------------------------------------------------------

## 72. Architecture Scorecard

Use each row once. Record actual sanitized observation/reference, timestamp and assessor, or explicitly unknown. For the illustrative profile, M means safety gate that must pass.

| Area | Gate | Status | Evidence ID/time |
| --- | --- | --- | --- |
| Cluster inventory/identity | M | unknown | — |
| Node inventory | — | unknown | — |
| Database ownership | M | unknown | — |
| Endpoint documentation | M | unknown | — |
| TLS | M | unknown | — |
| Authentication/ACL | M | unknown | — |
| Key naming | — | unknown | — |
| TTL policy | — | unknown | — |
| Command safety | M | unknown | — |
| Primary slot/shard topology | M | unknown | — |
| Replica topology/readiness | M | unknown | — |
| Failure-domain separation | M | unknown | — |
| Proxy health | M | unknown | — |
| Key distribution | — | unknown | — |
| Hash-tag design | — | unknown | — |
| Per-shard observability | M | unknown | — |
| Node capacity | — | unknown | — |
| Failover/recreation capacity | M | unknown | — |
| Management access | M | unknown | — |
| API inspection | — | unknown | — |
| Runbooks | — | unknown | — |
| Quorum survivability | M | unknown | — |
| Client recovery/correctness | M | unknown | — |
| Durability/backup recovery | M | unknown | — |
| Evidence freshness/completeness | M | unknown | — |

These 25 areas are individual review items. Cross-reference a risk register and scenario-specific RPO/RTO. A non-applicable claim must be separate from a not-yet-executed lab; deferred is unknown. A synthetic offline pass never overrides an actual missing live assessment.

------------------------------------------------------------------------

## 73. Score Interpretation

**Offline scorecard implementation.** Save as `foundation_scorecard.py` and run with Python 3.10+. The program consumes only synthetic fixtures, has no network/storage or administration commands, and never emits unconditional ACCEPT. It validates the 25-row checklist, computes score and coverage, and independently blocks safety or evidence gaps.

``` python
from copy import deepcopy

AREAS = (
    "cluster_identity", "node_inventory", "database_owner",
    "endpoint_documentation", "tls", "authentication",
    "key_naming", "ttl_policy", "command_safety", "shard_topology",
    "replica_topology", "failure_domains", "proxy_health",
    "key_distribution", "hash_tags", "shard_observability",
    "node_capacity", "failover_capacity", "management_access",
    "api_inspection", "runbooks", "quorum", "client_recovery",
    "durability_recovery", "evidence_freshness",
)
MANDATORY = {
    "cluster_identity", "database_owner", "endpoint_documentation",
    "tls", "authentication", "command_safety", "shard_topology",
    "replica_topology", "failure_domains", "proxy_health",
    "shard_observability", "failover_capacity", "management_access",
    "quorum", "client_recovery", "durability_recovery", "evidence_freshness",
}
POINTS = {"pass": 2, "partial": 1, "fail": 0, "unknown": 0}


def assess(rows: dict, *, live_evidence_verified: bool,
           open_critical_findings: int) -> dict:
    if not isinstance(rows, dict) or set(rows) != set(AREAS):
        raise ValueError("Missing or unexpected assessment areas")
    if type(live_evidence_verified) is not bool:
        raise ValueError("Evidence flag must be a boolean")
    if type(open_critical_findings) is not int or open_critical_findings < 0:
        raise ValueError("Invalid critical finding count")

    points = maximum = evaluated = applicable = 0
    blockers, unknowns, findings = [], [], []
    for area in AREAS:
        row = rows[area]
        if not isinstance(row, dict) or set(row) != {
            "status", "evidence", "na_approved"
        }:
            raise ValueError("Invalid row schema")
        state = row["status"]
        evidence = row["evidence"]
        if not isinstance(state, str) or state not in (*POINTS, "na"):
            raise ValueError("Invalid row status")
        if not isinstance(evidence, str) or type(row["na_approved"]) is not bool:
            raise ValueError("Invalid evidence or approval type")

        if state == "na":
            if area in MANDATORY or not row["na_approved"] or not evidence.strip():
                raise ValueError("Invalid N/A: mandatory or missing approval/rationale")
            continue
        if row["na_approved"]:
            raise ValueError("N/A approval on applicable row")
        if state != "unknown" and not evidence.strip():
            raise ValueError("Evaluated row requires evidence")

        applicable += 1
        maximum += 2
        points += POINTS[state]
        if state == "unknown":
            unknowns.append(area)
        else:
            evaluated += 1
        if area in MANDATORY and state != "pass":
            blockers.append(area)
        if state in ("partial", "fail"):
            findings.append(area)

    # Mandatory controls ensure maximum/applicable are always positive.
    if points * 100 >= maximum * 90:
        band = "90-100"
    elif points * 100 >= maximum * 75:
        band = "75-<90"
    elif points * 100 >= maximum * 50:
        band = "50-<75"
    else:
        band = "<50"

    if blockers or open_critical_findings:
        decision = "blocked-safety-gate"
    elif not live_evidence_verified:
        decision = "deferred-live-evidence"
    elif unknowns:
        decision = "incomplete-evidence"
    elif findings:
        decision = "owner-review-with-remediation"
    else:
        decision = "candidate-for-owner-review"
    return {
        "score_pct": round(100 * points / maximum, 2),
        "coverage_pct": round(100 * evaluated / applicable, 2),
        "band": band,
        "applicable": applicable,
        "mandatory_blockers": blockers,
        "unknowns": unknowns,
        "nonpass_findings": findings,
        "open_critical_findings": open_critical_findings,
        "decision": decision,
    }


def fixture(state: str = "pass") -> dict:
    return {key: {"status": state,
                  "evidence": "" if state == "unknown" else f"synthetic:{key}",
                  "na_approved": False}
            for key in AREAS}


def check_invalid(rows: dict, live=True, findings=0) -> None:
    try:
        assess(rows, live_evidence_verified=live,
               open_critical_findings=findings)
    except ValueError:
        return
    raise AssertionError("Invalid assessment accepted")


def main() -> None:
    def run(rows, live=True, critical=0):
        return assess(rows, live_evidence_verified=live,
                      open_critical_findings=critical)

    rows = fixture()
    original = deepcopy(rows)
    complete = run(rows)
    assert (complete["score_pct"], complete["coverage_pct"], complete["decision"]) == (
        100.0, 100.0, "candidate-for-owner-review")
    assert run(rows, live=False)["decision"] == "deferred-live-evidence"
    assert run(rows, critical=1)["decision"] == "blocked-safety-gate"
    assert rows == original
    high_score_blocked = fixture()
    high_score_blocked["tls"]["status"] = "fail"
    result = run(high_score_blocked)
    assert result["score_pct"] == 96.0 and result["decision"] == "blocked-safety-gate"
    assert result["mandatory_blockers"] == ["tls"]
    unknown_quorum = fixture()
    unknown_quorum["quorum"].update(status="unknown", evidence="")
    result = run(unknown_quorum)
    assert (result["score_pct"], result["coverage_pct"], result["decision"]) == (
        96.0, 96.0, "blocked-safety-gate")
    partial_replica = fixture()
    partial_replica["replica_topology"]["status"] = "partial"
    assert run(partial_replica)["decision"] == "blocked-safety-gate"
    unknown_non_gate = fixture()
    unknown_non_gate["hash_tags"].update(status="unknown", evidence="")
    assert run(unknown_non_gate)["decision"] == "incomplete-evidence"
    partial_non_gate = fixture()
    partial_non_gate["runbooks"]["status"] = "partial"
    assert run(partial_non_gate)["decision"] == "owner-review-with-remediation"
    na = fixture()
    na["hash_tags"] = {"status": "na", "evidence": "approved synthetic rationale",
                       "na_approved": True}
    assert (run(na)["applicable"], run(na)["score_pct"]) == (24, 100.0)
    all_unknown = run(fixture("unknown"), live=False)
    assert (all_unknown["score_pct"], all_unknown["coverage_pct"],
            all_unknown["decision"]) == (0.0, 0.0, "blocked-safety-gate")

    for name, patch in (
        ("tls", {"status": "na", "na_approved": True}),
        ("hash_tags", {"status": "na", "na_approved": False}),
        ("hash_tags", {"status": "na", "na_approved": True, "evidence": ""}),
        ("proxy_health", {"evidence": ""}),
        ("tls", {"status": "ok"}),
        ("tls", {"status": []}),
        ("tls", {"na_approved": "true"}),
        ("tls", {"na_approved": True}),
        ("tls", {"evidence": None}),
        ("tls", {"secret": "synthetic-invalid-field"}),
    ):
        bad = fixture()
        bad[name].update(patch)
        check_invalid(bad)
    missing = fixture()
    del missing["quorum"]
    check_invalid(missing)
    check_invalid({**fixture(), "unexpected": {}})
    check_invalid(fixture(), live="yes")
    check_invalid(fixture(), findings=-1)
    check_invalid(fixture(), findings=True)

    print("27 scorecard scenario and invalid-input checks passed")
    print("96% with failed TLS:", run(high_score_blocked))
    print("100% synthetic only:", run(rows, live=False))


if __name__ == "__main__":
    main()
```

``` bash
python3 foundation_scorecard.py
```

Run without Python optimization flags (assertions must remain enabled). Expected: checks pass, one failed TLS safety control yields 96% but a blocked decision, and perfect synthetic scores with no verified live evidence remain deferred.

Interpret the bands as descriptive internal tutorial ranges, not Redis vendor standards: 90–100 high score, 75–<90 gaps, 50–<75 significant gaps, below 50 low evidence/control maturity. Unknowns count as zero; approved nonmandatory N/A rows leave the denominator. Compare only equivalent control profiles. The flag for live-evidence verification is an input assertion in a model, not proof of evidence or a live approval. An authorized assessor must verify each evidence reference and actual risk register, resolve all mandatory gates and approve any allowed noncritical conditions separately. The script never authorizes production.

------------------------------------------------------------------------

# Phase 29 --- Production Acceptance Decision

## 74. Decision Template

Record a decision for the actual assessed environment, not a hypothetical one:

``` text
Environment / cluster identity / database UID:
Platform and database engine version:
Assessment date (UTC), scope and assessor:
Evidence provenance: live / offline / unknown (per item)
Score and evidence coverage:
Mandatory blockers:
Open critical/high/medium risks and owners:
Required failure models + observed RPO/RTO:
Live execution limitations:
Decision:
[ ] DEFERRED — missing live evidence or approval
[ ] REJECT / REMEDIATION REQUIRED
[ ] CANDIDATE FOR OWNER REVIEW
[ ] ACCEPT / ACCEPT WITH CONDITIONS (authorized reviewer only)
Actions and accountable owners:
Deadlines and retest date:
Approval record:
```

An aggregate score alone never permits ACCEPT or ACCEPT WITH CONDITIONS. Mandatory security, ownership, deployment, replication, quorum, capacity, recovery and evidence controls must pass; no unresolved critical risk; actual verified live evidence, retest and named approvers must exist. Conditions apply only to appropriately approved noncritical risks with mitigation, due date and owner. If the environment is untested, mark DEFERRED regardless of complete documentation.

------------------------------------------------------------------------

# Phase 30 --- Runbooks

## 75. Runbook --- Architecture Inspection

``` text
1. Confirm cluster identity.
2. Record timestamp.
3. Inspect Cluster Manager.
4. Run rladmin status.
5. Inventory nodes.
6. Inventory databases.
7. Inventory shards.
8. Inventory proxies.
9. Map primary/replica pairs.
10. Map failure domains.
11. Validate endpoints.
12. Review key design.
13. Review hash tags.
14. Review per-shard metrics.
15. Review node capacity.
16. Retrieve REST API state.
17. Record risks.
18. Update architecture diagram.
```

Separate offline preparation from live inspection; use approved exact scope and identity, least privilege, timestamps and projections. Record actual observations separately from inferred results, unknowns and risk register. Stop on wrong identity, TLS/role failure, raw data or unhealthy/ambiguous state. Do not submit mutations during inspection.

------------------------------------------------------------------------

## 76. Runbook --- New Database Foundation Review

``` text
1. Identify owner.
2. Identify business criticality.
3. Define endpoint/TLS.
4. Define authentication.
5. Define memory limit.
6. Define eviction behavior.
7. Define shard requirement.
8. Define replication requirement.
9. Define failure-domain requirement.
10. Define persistence requirement.
11. Define backup requirement.
12. Review key naming.
13. Review TTL policy.
14. Review hash tags.
15. Review multi-key commands.
16. Review client pooling/timeouts/retries.
17. Define monitoring.
18. Define runbooks.
19. Complete acceptance scorecard.
```

Explicitly validate source of truth/retention, business fault model/RPO/RTO, eligible shard/replica/quorum/proxy capacity under peak and failure, hash policy and cluster-aware client compatibility, restore evidence and app acknowledgment/retry behavior. Evaluate gates before any provisioning/acceptance change; documentation alone does not satisfy environment acceptance.

------------------------------------------------------------------------

## 77. Runbook --- Foundation Incident Triage

``` text
1. Confirm affected database.
2. Confirm endpoint.
3. Check DNS/TCP/TLS.
4. Check database health.
5. Check proxies.
6. Check shards.
7. Check replication.
8. Check node health.
9. Check shard CPU/memory/ops.
10. Check command behavior.
11. Check hot/big keys.
12. Check key distribution/hash tags.
13. Check recent changes.
14. Build timeline.
15. Mitigate based on evidence.
16. Validate service and HA recovery.
```

Page named owner according to impact, protect the management plane from retry overload, use bounded diagnostics and reconcile uncertain writes. No forced failover, shard-count change or full scan during triage. Separate service SLO recovery, data reconciliation and full HA restoration; record remaining risks, timestamps and escalation/approval.

------------------------------------------------------------------------

# Phase 31 --- Final Acceptance Checklist

## 78. Cluster

-   [ ] Correct cluster identified.
-   [ ] Cluster health inspected.
-   [ ] Cluster Manager accessible.
-   [ ] `rladmin` inspection successful.
-   [ ] REST API inspection successful.
-   [ ] Current alerts reviewed.

- [ ] Verified product release, approved cluster identity, voting membership and quorum evidence.
- [ ] Separate read-only management scope and accurate observation timestamps.

------------------------------------------------------------------------

## 79. Nodes

-   [ ] All nodes inventoried.
-   [ ] Node status recorded.
-   [ ] Failure domains recorded.
-   [ ] CPU capacity reviewed.
-   [ ] Memory capacity reviewed.
-   [ ] Network considerations reviewed.
-   [ ] Single-node failure headroom considered.

- [ ] Quorum-only/data-node eligibility and placement capacity verified.
- [ ] Required rack/zone failure scenario and survivor-capacity assumptions documented.

------------------------------------------------------------------------

## 80. Databases

-   [ ] All databases inventoried.
-   [ ] Owners recorded.
-   [ ] Criticality recorded.
-   [ ] Endpoints recorded.
-   [ ] Memory configuration recorded.
-   [ ] Shard counts recorded.
-   [ ] Replication recorded.

- [ ] Actual vs intended configuration and exact approved UID/name recorded.
- [ ] Owner-approved retention, criticality, data-source and fault-specific RPO/RTO documented.

------------------------------------------------------------------------

## 81. Connectivity

-   [ ] DNS validated.
-   [ ] TCP validated.
-   [ ] TLS validated.
-   [ ] Authentication validated.
-   [ ] Redis `PING` validated.
-   [ ] Credentials handled securely.

- [ ] Exact verified certificate chain/SAN and approved endpoint established before credentials.
- [ ] Application connection pool and supported routing/retry policy assessed separately from PING.

------------------------------------------------------------------------

## 82. Data Model

-   [ ] Key naming reviewed.
-   [ ] Key ownership clear.
-   [ ] TTL policy reviewed.
-   [ ] Memory use inspected.
-   [ ] Large/unbounded collection risk reviewed.
-   [ ] Schema/version strategy considered.

- [ ] Known synthetic fixture memory measured only if authorized; no production key discovery or values used.
- [ ] TTL ownership and non-expiring exceptions approved.

------------------------------------------------------------------------

## 83. Commands

-   [ ] Bounded discovery justified and topology-aware; SCAN is not proof of ownership.
-   [ ] `KEYS *` avoided operationally.
-   [ ] Large-key deletion strategy understood.
-   [ ] Conditional-write semantics understood.
-   [ ] Expiration semantics understood.
-   [ ] Multi-key behavior reviewed.

- [ ] Cross-slot atomicity and retry ambiguity understood for the deployed mode.
- [ ] Exact confirmed-run manifest cleanup verified or deferred.

------------------------------------------------------------------------

## 84. Sharding

-   [ ] Primary shards mapped.
-   [ ] Hash-tag usage reviewed.
-   [ ] Low-cardinality tag risk reviewed.
-   [ ] Per-shard CPU reviewed.
-   [ ] Per-shard memory reviewed.
-   [ ] Per-shard operations reviewed.
-   [ ] Hot-shard risk reviewed.

- [ ] Actual hashing policy, full primary slot ownership and migration state verified; no unapproved policy changes.

------------------------------------------------------------------------

## 85. Replication

-   [ ] Replication enabled where required.
-   [ ] Primary/replica pairs mapped.
-   [ ] Node separation validated.
-   [ ] Failure-domain separation validated.
-   [ ] Degraded-HA process understood.
-   [ ] Failover implications understood.
-   [ ] RPO/RTO assumptions documented.

- [ ] Both cluster and DB replica HA, sync/lag evidence, grace/cooldown and eligible recreation capacity assessed.
- [ ] Service recovery and protection recovery separate; acknowledged-write/reconciliation risk and restore evidence documented.

------------------------------------------------------------------------

## 86. Proxies

-   [ ] Proxies inventoried.
-   [ ] Proxy health reviewed.
-   [ ] Request path understood.
-   [ ] Endpoint/proxy relationship documented.

- [ ] Active endpoint/proxy binding and observed reachability verified for target mode.

------------------------------------------------------------------------

## 87. Administration

-   [ ] UI access follows least privilege.
-   [ ] CLI access follows least privilege.
-   [ ] API access follows least privilege.
-   [ ] TLS verification enabled.
-   [ ] Secrets excluded from code.
-   [ ] Read-only inspection workflow documented.
-   [ ] Change guardrails understood.
-   [ ] Audit requirements understood.

- [ ] API acceptance vs completed action, protected projected snapshots, read-only role scope and unknown mutation outcome controls assessed.

------------------------------------------------------------------------

## 88. Operations

-   [ ] Architecture diagram created.
-   [ ] Risk register created.
-   [ ] Node-loss tabletop completed.
-   [ ] Replica-loss tabletop completed.
-   [ ] Hot-shard tabletop completed.
-   [ ] Endpoint-failure tabletop completed.
-   [ ] API-failure tabletop completed.
-   [ ] Key-design tabletop completed.
-   [ ] Missing-TTL tabletop completed.
-   [ ] Unsafe-command tabletop completed.
-   [ ] Troubleshooting drill completed.
-   [ ] Readiness scorecard completed.
-   [ ] Acceptance decision recorded.

- [ ] Mandatory scorecard gates and open critical risk register reviewed by authorized owner.
- [ ] Offline/tabletop completion explicitly distinguished from actual live acceptance.
- [ ] Evidence provenance and approval/retest plan recorded.

------------------------------------------------------------------------

# Phase 32 --- Cleanup

## 89. Find Only Lab Keys

The confirmed-creation manifest LAB_KEYS from Section 19 is the sole candidate cleanup list for this exclusive disposable run. Before cleanup, review only the names in the same isolated session; never derive ownership from SCAN results, wildcard matches or another run's prefix.

``` bash
printf '%s
' "$LAB_PREFIX"
for key in "${LAB_KEYS[@]}"; do
  lab_owned "$key" || break
  printf '%s
' "$key"
done
```

If an operation timed out before a successful creation reply, its key is not in the manifest. It may still exist. Preserve the exact synthetic key and failure context; reconcile with the test owner using supported approved exact-key inspection, then obtain explicit ownership before any cleanup. Don't assume a failed collection script always leaves a TTL; this is why a dedicated disposable database and expert reconciliation are required. If the run is no longer valid, do not search/delete by pattern.

------------------------------------------------------------------------

## 90. Delete Exact Lab Keys

Use the same connection, run ID, approval and confirmed key array. Preflight every key before deleting any; then verify each absence. Never issue wildcard deletes, FLUSHDB/FLUSHALL, or assume a partial SCAN is sufficient evidence.

``` bash
lab_cleanup() {
  local key count exists
  [[ "$LAB_WRITES_APPROVED" == yes ]] || return 1
  for key in "${LAB_KEYS[@]}"; do
    lab_scope "$key" || { echo "Cleanup scope rejected" >&2; return 1; }
  done
  for key in "${LAB_KEYS[@]}"; do
    lab_scope "$key" || return 1
    count=$(redis_cli UNLINK "$key") || return 1
    [[ "$count" == 0 || "$count" == 1 ]] || return 1
    exists=$(redis_cli EXISTS "$key") || return 1
    [[ "$exists" == 0 ]] || return 1
  done
  LAB_KEYS=()
  LAB_WRITES_APPROVED=no
}
lab_cleanup
```

Expected: absence of every confirmed key (expired keys return 0 from UNLINK). Stop on ambiguous deletion/verification or changed connection; retain the manifest and contact the owner rather than widening cleanup or blindly replaying the entire run. If UNLINK is not supported, stop or allow verified expiring keys to expire; for potentially unexpired collection failures use owner-approved exact-key reconciliation. Do not fall back to a broad DEL. After recording cleanup and any unresolved synthetic key with the test owner, clear local secrets and close the dedicated data shell:

``` bash
unset REDISCLI_AUTH REDIS_PASSWORD REDIS_USERNAME REDIS_HOST REDIS_PORT
unset REDIS_ARGS TLS_ARGS OPENSSL_ARGS REDIS_CA_CERT REDIS_CLIENT_CERT REDIS_CLIENT_KEY
unset LAB_KEYS LAB_PREFIX LAB_CONNECTION RUN_ID LAB_WRITES_APPROVED
unset COLLECTION_SCRIPT COUNTER_SCRIPT
unset -f lab_init lab_scope lab_owned lab_expect lab_ttl lab_new_string \
  lab_new_collection lab_counter lab_scan lab_cleanup
```

If a helper was not defined because an exercise was skipped, close the shell and ensure credentials are cleared anyway. Do not confuse clearing local variables with secret revocation. No platform-level deletion is part of cleanup.

------------------------------------------------------------------------

## 91. Part 1 Knowledge Validation

You should now be able to explain:

1.  What Redis Enterprise / Redis Software provides beyond a single
    Redis process.
2.  The difference between cluster, node, database, shard, replica,
    proxy, and endpoint.
3.  How an application connects to a database.
4.  Why DNS, TCP, TLS, authentication, and application behavior are
    separate troubleshooting layers.
5.  How Redis data types influence application design and memory.
6.  Why TTL is part of cache lifecycle engineering.
7.  Why command semantics and complexity matter operationally.
8.  Why `SCAN` is preferred over broad blocking discovery patterns.
9.  How databases are configured and identified.
10. How shards are placed across nodes.
11. Why primary/replica separation matters.
12. Why failure domains matter beyond individual nodes.
13. What the proxy/routing layer does.
14. How hash slots and hash tags influence key placement.
15. Why low-cardinality hash tags can create concentration.
16. The difference between a hot key and hot partition.
17. Why more shards do not fix a single hot key.
18. The difference between sharding and replication.
19. Why replication is not backup.
20. Why application recovery does not necessarily mean HA is fully
    restored.
21. The difference between availability and durability.
22. Why client retry behavior matters during failover.
23. The roles of Cluster Manager, `rladmin`, and REST API.
24. Why administrative automation should be idempotent.
25. Why production acceptance requires evidence rather than assumptions.

26. Why can't a high readiness score override a failed or unknown mandatory gate?
27. Why must offline documentation/test evidence be distinguished from live acceptance?
28. Why does cluster quorum differ from a surviving data copy?
29. How do you prevent expired keys from being recreated by a retry or an increment?
30. What is the difference between a confirmed creation manifest and SCAN-based discovery?

------------------------------------------------------------------------

## 92. Part 1 Completion Criteria

Part 1 can be considered complete when the learner can independently:

``` text
discover a Redis Enterprise cluster
inventory its nodes and databases
validate application connectivity
map shards and replicas
map proxies
review failure domains
review key design
review hash-tag strategy
identify shard skew
inspect replication
use UI, rladmin, and REST API
perform a node-loss tabletop
perform evidence-driven troubleshooting
produce a readiness scorecard
```

This is a learner capability checklist, not a certificate of actual deployment health. Track separately (1) content reviewed, (2) offline exercises/tabletops passed, (3) applicable live inspection/write verification completed and (4) authorized environment acceptance. Mark live items deferred until actual version-specific evidence is recorded. A 100% synthetic score cannot complete gates 3 or 4.

------------------------------------------------------------------------

## 93. Key Takeaways

1.  Production Redis operations begin with architecture visibility.
2.  A healthy `PING` is only one small part of readiness.
3.  Database topology must be mapped to physical nodes and failure
    domains.
4.  Application connectivity must be validated layer by layer.
5.  Key design, TTL policy, and command semantics are operational
    concerns.
6.  Compare shard-level and node/proxy metrics in the same observation window; averages alone can mask skew.
7.  Hash tags can intentionally help co-location or accidentally destroy
    distribution.
8.  Replication provides HA but is not a backup.
9.  Service restoration and full HA protection are separate milestones; replica loss must remain tracked.
10. Capacity must account for failures, not only normal operation.
11. UI, `rladmin`, and REST API provide complementary views of the
    platform.
12. Production changes require current-state evidence, validation, and
    auditability.
13. Failure table-tops expose architecture weaknesses before incidents
    do.
14. A maintained architecture diagram and risk register are core SRE
    artifacts.
15. Part 1 establishes the foundation required for deeper caching,
    performance, HA, security, observability, and recovery engineering.

------------------------------------------------------------------------

## 94. References

Official documentation reviewed 2026-12-22; select the installed software version and verify engine/command support:

- [Durability and HA](https://redis.io/docs/latest/operate/rs/databases/durability-ha/)
- [Database clustering and hashing](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Replica HA policies](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
- [Quorum-only nodes](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [OSS Cluster API](https://redis.io/docs/latest/operate/rs/databases/configure/oss-cluster-api/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
- [REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/)
- [REST API permissions](https://redis.io/docs/latest/operate/rs/references/rest-api/permissions/)
- [Database requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
- [Certificates](https://redis.io/docs/latest/operate/rs/security/certificates/)
- [Monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Prometheus v1-to-v2 mapping](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v1-to-v2/)
- [Redis OSS Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Multi-key command behavior](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Lua API and ACL checks](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [TTL](https://redis.io/docs/latest/commands/ttl/)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [HSET](https://redis.io/docs/latest/commands/hset/)
- [ZADD](https://redis.io/docs/latest/commands/zadd/)
- [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
- [INCRBY](https://redis.io/docs/latest/commands/incrby/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Management port configurations](https://redis.io/docs/latest/operate/rs/networking/port-configurations/)
- [Replication consistency](https://redis.io/docs/latest/operate/rs/databases/durability-ha/consistency/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [PING](https://redis.io/docs/latest/commands/ping/)

The corrected Chapters 01–09 provide additional focused official references. Offline syntax, mocked shell replies and synthetic scorecards do not prove Redis Software script behavior, live authentication, server compatibility, failover, performance or readiness.

------------------------------------------------------------------------

# Part 1 Status

**Part 1 --- Foundations & Architecture: DOCUMENTATION REVIEW COMPLETE (Chapters 01–10)**

Offline implementation/checks are recorded in the validation pull request. Live cluster labs, controlled HA testing, actual architecture acceptance and publication remain pending. This is not a production certification.

Foundation chapters:

``` text
01 Redis Enterprise Fundamentals & Architecture
02 Connecting to Redis Enterprise — Clients, Endpoints, TLS & Connection Management
03 Redis Data Types, Key Design & Memory-Aware Data Modeling
04 Redis Commands, Command Semantics & Safe Operations
05 Redis Enterprise Databases, Endpoints & Configuration
06 Redis Enterprise Nodes, Shards, Proxies & Placement
07 Hash Slots, Key Distribution & Sharding Internals
08 Replication Architecture & Primary/Replica Behavior
09 Redis Enterprise Administration Interfaces — UI, rladmin & REST API
10 Architecture Inspection & Foundation Acceptance Lab
```

------------------------------------------------------------------------

# Next Chapter

**[Chapter 11 --- TTL, Expiration & Cache Freshness Engineering](11-ttl-expiration-cache-freshness-engineering.md)**

Chapter 11 begins:

**Part 2 --- Caching & Application Engineering**

It will cover:

-   TTL architecture
-   expiration semantics
-   active vs passive expiration concepts
-   cache freshness
-   TTL selection
-   TTL jitter
-   stale-data risk
-   synchronized expiration
-   cache avalanche prevention
-   TTL auditing
-   missing-TTL detection
-   expiration labs
-   failure injection
-   production cache-freshness runbooks
