# Chapter 03 — Redis Data Types, Key Design & Memory-Aware Data Modeling

[← Previous · 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 04 →](04-redis-commands-command-semantics-safe-operations.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Data modeling, memory inspection, TTL design, failure
injection, and production design review

------------------------------------------------------------------------

## 1. Objective

Redis performance depends heavily on data modeling.

Two applications can store the same logical information in Redis but
produce very different:

-   memory consumption
-   command latency
-   network traffic
-   CPU usage
-   key counts
-   expiration behavior
-   operational risk

This chapter teaches how to choose Redis data types and key structures deliberately rather than treating Redis as a generic key/value bucket.

**Validation scope (2026-12-22):** Static review against official Redis and Redis Software documentation. Verify deployed software, database engine version, clustering/Active-Active mode and permissions. Parts 1–16 contain illustrative commands, not instructions to run on existing data; execute only the guarded, isolated lab in Sections 47–79. No live Enterprise environment was used for review.

By the end, you should be able to:

-   Explain the major Redis data types.
-   Choose between strings and hashes for object storage.
-   Use lists, sets, sorted sets, and streams appropriately.
-   Understand that serialized JSON stored with `SET` is still a Redis
    string.
-   Distinguish serialized JSON from the Redis JSON data
    type/capability.
-   Design predictable key namespaces.
-   Include tenant, authorization, version, and query dimensions when
    required.
-   Avoid sensitive information in key names.
-   Apply TTLs intentionally.
-   Understand how data-model choices affect memory.
-   Inspect memory usage for individual keys.
-   Detect type mismatches.
-   Recognize big-key and hot-key risks.
-   Avoid unbounded collections.
-   Inspect keyspace safely with `SCAN`.
-   Build and compare several Redis models in a hands-on lab.
-   Perform a production data-model review before an application
    launches.

------------------------------------------------------------------------

# Part 1 --- Redis Data Modeling Fundamentals

## 2. Redis Is More Than `GET` and `SET`

The simplest Redis mental model is:

``` text
key -> value
```

Example:

``` text
SET customer:1001 "Alice"
```

But Redis values can have different native data structures.

Common types include:

``` text
String
Hash
List
Set
Sorted Set
Stream
```

Additional Redis capabilities can provide structures such as JSON and
search/query functionality depending on product configuration.

Choosing the correct structure affects:

``` text
memory
CPU
network
atomicity
application complexity
operational behavior
```

------------------------------------------------------------------------

## 3. Inspect a Key's Type

Use:

``` text
TYPE <key>
```

Example:

``` text
SET tutorial:chapter03:name "Alice"
TYPE tutorial:chapter03:name
```

Expected:

``` text
string
```

Type awareness matters because commands operate on specific data types.

For example:

``` text
GET
```

expects a string.

Running `GET` against a hash produces:

``` text
WRONGTYPE
```

WRONGTYPE generally indicates an application/data-type mismatch, not corruption. Crucially, SET can overwrite an existing key of any type and normally discards its TTL. Do not use SET to blindly fix a type mismatch.

------------------------------------------------------------------------

# Part 2 --- Strings

## 4. Redis Strings

Strings store binary-safe byte sequences. STRLEN measures bytes, not Unicode characters. Redis strings have a default maximum size of 512 MB; this is a limit, not a recommended payload. Set much smaller workload-specific bounds.

Examples:

``` text
SET tutorial:chapter03:user:1001:name "Alice"
GET tutorial:chapter03:user:1001:name
```

Strings can store:

``` text
text
integers
floating-point representations
serialized JSON
binary data
serialized application objects
```

Common commands:

``` text
SET
GET
MSET
MGET
INCR
INCRBY
DECR
APPEND
STRLEN
GETRANGE
```

------------------------------------------------------------------------

## 5. Whole-Object String Pattern

An application may serialize an entire object:

``` text
SET tutorial:chapter03:product:1001 '{"name":"Keyboard","price":49.99,"stock":25}'
```

Read:

``` text
GET tutorial:chapter03:product:1001
```

Advantages:

``` text
simple
one GET
one SET
natural cache-aside representation
easy whole-object replacement
```

Disadvantages:

``` text
changing one field may require replacing the entire object
larger network payload for partial access
application owns serialization/deserialization
```

This pattern is often appropriate for cached API/database objects. GET followed by SET is not an atomic read-modify-write; concurrent updates can be lost. Use a supported transaction/version check or atomic server-side operation where necessary.

------------------------------------------------------------------------

## 6. Serialized JSON Is Still a String

This:

``` text
SET product:1001 '{"name":"Keyboard"}'
```

creates:

``` text
TYPE product:1001
-> string
```

It does **not** automatically create a Redis JSON document.

This distinction matters operationally.

A serialized JSON string is manipulated with string commands.

A native Redis JSON document uses JSON-specific commands/capabilities
where enabled.

Do not mix these models accidentally.

------------------------------------------------------------------------

## 7. Atomic Counters

Strings can represent numeric counters.

Example:

``` text
SET tutorial:chapter03:requests 0
INCR tutorial:chapter03:requests
INCR tutorial:chapter03:requests
GET tutorial:chapter03:requests
```

Expected:

``` text
2
```

INCR is atomic for the key and interprets the string as a signed 64-bit integer. It initializes a missing key to zero before incrementing; an existing TTL is preserved but a new counter does not automatically expire. A timeout can hide an executed increment, so do not blindly retry. Rate-limit counters need a deliberate atomic increment/expiration policy.

Useful examples:

``` text
request counters
rate-limit counters
sequence-like values
usage counters
```

Counters can become hot keys under extreme concurrency, which later
performance chapters address.

------------------------------------------------------------------------

# Part 3 --- Hashes

## 8. Redis Hashes

A hash stores binary-safe string field/value pairs under one key, not independently typed nested documents. HINCRBY interprets a field as an integer. Key TTL expires the whole hash; hash field expiration (HEXPIRE) requires supported engine versions (Redis 7.4+) and is distinct from key TTL.

Example:

``` text
HSET tutorial:chapter03:user:1001 name "Alice" status "active" region "us-east"
```

Read one field:

``` text
HGET tutorial:chapter03:user:1001 status
```

Read all fields only for a deliberately small hash:

``` text
HGETALL tutorial:chapter03:user:1001
```

------------------------------------------------------------------------

## 9. Hash Use Cases

Hashes are useful when:

``` text
one logical object has multiple fields
fields are accessed independently
fields are updated independently
```

Example:

``` text
user:1001
|
+-- name
+-- email
+-- status
+-- region
```

Commands:

``` text
HSET
HGET
HMGET
HGETALL
HDEL
HEXISTS
HINCRBY
HLEN
HSCAN
```

------------------------------------------------------------------------

## 10. Partial Updates

Suppose:

``` text
HSET tutorial:chapter03:product:1002 name "Mouse" price "19.99" stock "25"
```

Update only stock:

``` text
HSET tutorial:chapter03:product:1002 stock "24"
```

Redis does not need the application to replace the entire object.

This can reduce:

``` text
serialization
network payload
application work
```

when partial updates are common. Individual HSET is atomic; multiple independent calls are not a transaction. HSET reports newly added fields (an update can return 0), preserves an existing key TTL, and does not automatically set an expiry when creating a hash.

------------------------------------------------------------------------

## 11. String vs Hash

Suppose we store:

``` text
Product:
ID: 1001
Name: Keyboard
Price: 49.99
Stock: 25
```

### String model

``` text
SET demo:product:1001:string '{"name":"Keyboard","price":"49.99","stock":"25"}' NX EX 600
```

### Hash model

``` text
HSET demo:product:1001:hash name "Keyboard" price "49.99" stock "25"
EXPIRE demo:product:1001:hash 600
```

Use distinct keys for these equivalent logical representations; never overwrite one model with the other in place. Neither is universally better.

Choose based on access patterns.

### Prefer a string when

``` text
application usually reads whole object
application usually replaces whole object
serialized source representation is already available
cache is primarily whole-response caching
```

### Prefer a hash when

``` text
fields are independently accessed
fields are independently updated
atomic field increments are useful
partial retrieval is common
```

------------------------------------------------------------------------

# Part 4 --- Lists

## 12. Redis Lists

Lists are ordered sequences of strings. LPUSH inserts arguments at the head in sequence (LPUSH key a b c produces c,b,a); RPUSH appends. LRANGE uses inclusive stop indices; negative indices count from the tail. Prefer bounded reads.

Example:

``` text
LPUSH tutorial:chapter03:recent-events event3 event2 event1
```

Read:

``` text
LRANGE tutorial:chapter03:recent-events 0 -1
```

Common commands:

``` text
LPUSH
RPUSH
LPOP
RPOP
LRANGE
LLEN
LTRIM
```

Potential use cases:

``` text
bounded recent-event lists
simple queues
recent-history buffers
```

For durable messaging and consumer-group semantics, Redis Streams are
generally a more appropriate model.

------------------------------------------------------------------------

## 13. Bound Lists

Avoid indefinitely growing lists.

Example bounded pattern:

``` text
LPUSH application:recent-events <event>
LTRIM application:recent-events 0 999
```

LTRIM 0 999 retains at most 1,000 elements because the range is inclusive. Separate LPUSH and LTRIM calls are not atomic; interruption can leave the list larger. Use a supported single-key transaction or bounded script when a strict bound is required, with error handling. Large trims can be costly.

Unbounded collections can cause:

``` text
memory growth
large-key problems
slow operations
difficult migrations
recovery overhead
```

------------------------------------------------------------------------

# Part 5 --- Sets

## 14. Redis Sets

Sets hold unique unordered strings. Duplicate additions do not increase cardinality; SADD returns newly added members. Prefer SISMEMBER and SCARD to full SMEMBERS for large sets.

Example:

``` text
SADD tutorial:chapter03:user:1001:roles admin viewer
```

Check membership:

``` text
SISMEMBER tutorial:chapter03:user:1001:roles admin
```

Expected:

``` text
1
```

Read members:

``` text
SMEMBERS tutorial:chapter03:user:1001:roles
```

Common commands:

``` text
SADD
SREM
SISMEMBER
SCARD
SMEMBERS
SSCAN
SINTER
SUNION
SDIFF
```

------------------------------------------------------------------------

## 15. Set Use Cases

Sets are useful for:

``` text
unique membership
tags
permissions
feature membership
deduplicated IDs
relationship sets
```

Example:

``` text
feature:beta:users
|
+-- user1001
+-- user1007
+-- user1044
```

Before using one huge set, estimate maximum cardinality and design member removal. Key-level expiration removes the entire set. Cached permission membership is not the authorization authority: handle freshness, invalidation and current access checks.

------------------------------------------------------------------------

# Part 6 --- Sorted Sets

## 16. Redis Sorted Sets

Sorted sets order unique string members by double-precision numeric scores; equal scores are ordered lexicographically (reversed in descending order). Scores are not arbitrary-precision numbers, so choose suitable timestamp/ranking representations.

Example:

``` text
ZADD tutorial:chapter03:leaderboard 1500 alice 2200 bob 1800 carol
```

Read ordered ranking:

``` text
ZRANGE tutorial:chapter03:leaderboard 0 -1 WITHSCORES
```

Descending ranking:

``` text
ZRANGE tutorial:chapter03:leaderboard 0 2 REV WITHSCORES
```

Redis 6.2+ supports ZRANGE REV; earlier releases can use ZREVRANGE. Bound rank ranges in production.

Common commands:

``` text
ZADD
ZRANGE
ZREVRANGE (legacy)
ZRANK
ZREVRANK
ZSCORE
ZINCRBY
ZCARD
ZREM
ZSCAN
```

------------------------------------------------------------------------

## 17. Sorted Set Use Cases

Typical patterns:

``` text
leaderboards
priority ranking
time-ordered indexes
scored recommendations
scheduling indexes
```

Example time-based index:

``` text
ZADD job:schedule 1791400000 job:1001
```

The score can represent a timestamp.

Be deliberate about collection growth.

------------------------------------------------------------------------

# Part 7 --- Streams

## 18. Redis Streams

Streams are append-oriented event/message structures with ordered entry IDs and field/value pairs; '*' requests an automatically generated ID. Consumer groups record deliveries and pending acknowledgments but do not guarantee exactly-once processing or durable recovery. Plan idempotency, acknowledgments, retention, persistence and recovery.

Example:

``` text
XADD tutorial:chapter03:events '*' type login user 1001
```

Read:

``` text
XRANGE tutorial:chapter03:events - + COUNT 10
```

Common concepts:

``` text
stream entry
entry ID
consumer group
consumer
pending entries
acknowledgment
```

Streams are covered deeply later.

For Chapter 03, understand that a Stream is not merely a List with a
different command name.

------------------------------------------------------------------------

## 19. Stream Growth

An unbounded stream can consume increasing memory.

Bound growth deliberately.

Example approximate trimming:

``` text
XADD tutorial:chapter03:bounded-stream MAXLEN ~ 1000 '*' type test value 1
```

MAXLEN ~ 1000 is approximate and can retain more entries; it bounds entry count, not bytes or age. Exact trimming may cost more. Trimming can remove entries still required by consumers, including pending entries. Coordinate retention with lag/replay and check release-specific consumer-group trimming options. Retention requirements should be based on:

``` text
consumer lag
recovery needs
event rate
memory budget
```

not an arbitrary number copied from another system.

------------------------------------------------------------------------

# Part 8 --- Redis JSON

## 20. Native JSON vs Serialized JSON

Serialized JSON string:

``` text
SET customer:1001 '{"name":"Alice","status":"active"}'
```

Type:

``` text
TYPE customer:1001
```

returns:

``` text
string
```

Where Redis JSON capability is enabled, a native JSON document can use
JSON commands such as:

``` text
JSON.SET
JSON.GET
```

Example conceptually:

``` text
JSON.SET customer:1001:json $ '{"name":"Alice","status":"active"}'
```

Use a separate key from the serialized string example: JSON.SET cannot mutate a preexisting non-JSON string as a JSON document. Use JSON.TYPE for a document path and JSON.GET for retrieval. Verify the database's JSON capability.

Validate product/database capabilities first.

Redis JSON and Search are covered in a dedicated advanced chapter.

------------------------------------------------------------------------

# Part 9 --- Key Design

## 21. Key Naming Convention

A useful convention is:

``` text
<service>:<entity>:<id>:<attribute/version>
```

Examples:

``` text
catalog:product:1001:v1
patient360:session:abc123
claims:member:1001:summary:v2
auth:ratelimit:user:1001
```

Colons are a convention.

They do not create directories.

------------------------------------------------------------------------

## 22. Key Names Should Explain Ownership

Compare:

``` text
1001
```

with:

``` text
catalog:product:1001:v1
```

The second communicates:

``` text
owner/service = catalog
entity = product
ID = 1001
version = v1
```

Use concise stable names; keys consume memory too. Canonicalize or length-delimit user-derived dimensions to avoid ambiguous names. Standard hashing supports a single hash tag such as catalog:{product-1001}:details to colocate related keys for multi-key operations. Avoid a constant tag for all keys: this concentrates traffic/storage on one shard. Verify effective standard/custom hashing and release-specific cross-slot support.

------------------------------------------------------------------------

## 23. Include All Cache Dimensions

Suppose an API response varies by:

``` text
patient
region
language
permission scope
```

This may be unsafe:

``` text
patient:1001:summary
```

because different callers could receive different representations.

A conceptual key might require:

``` text
patient360:tenant:opaque-tenant:subject:opaque-id:region:us-east:lang:en:authz:policy-fingerprint:v2
```

Role alone may not represent row-level access, consent, identity, policy version or personalization. Canonicalize all output-changing inputs (or a collision-resistant digest), including tenant and effective authorization context where necessary. Authorize the current request before returning cached data; invalidate/version results when access changes.

Principle:

> Every input that changes the cached output may need representation in
> the cache identity.

Failure to do this can become a correctness or security issue.

------------------------------------------------------------------------

## 24. Multi-Tenant Key Design

For multi-tenant applications:

``` text
service:tenant:<tenant-id>:entity:<id>
```

Example:

``` text
billing:tenant:acme:invoice:1001
```

This can reduce accidental key collisions.

However:

> A key prefix is not an access-control boundary.

Enforce scoped ACL identities/key patterns where supported and application/database tenant isolation. Separate databases or infrastructure may be required for compliance, quotas or noisy neighbors. Prefixes alone provide neither security nor resource isolation.

------------------------------------------------------------------------

## 25. Do Not Put Secrets in Keys

Avoid:

``` text
session:<password>
token:<access-token>
api-key:<secret>
```

Key names can appear in:

``` text
diagnostic output
monitoring
memory analysis
debug logs
support artifacts
```

Use non-sensitive identifiers.

------------------------------------------------------------------------

## 26. Sensitive Personal Data in Key Names

Avoid unnecessarily embedding:

``` text
patient names
email addresses
SSNs
medical identifiers
other sensitive data
```

Prefer opaque internal IDs where possible.

Example:

``` text
patient:9f72c1:summary
```

instead of:

``` text
patient:<direct-personal-identifier>:summary
```

------------------------------------------------------------------------

## 27. Key Versioning

Versioning can make cache schema changes safer.

Example:

``` text
catalog:product:1001:v1
catalog:product:1001:v2
```

Application deployment can begin reading:

``` text
v2
```

while old `v1` keys expire naturally.

This can reduce bulk invalidation. Old/new schema versions can coexist during a rollout, increasing memory consumption. Account for deployment overlap, TTL, compatibility and rollback, and ensure stale representations cannot leak after access-policy changes.

------------------------------------------------------------------------

# Part 10 --- TTL Design

## 28. TTL Is Part of the Data Model

Set expiration:

``` text
EXPIRE key 300
```

or atomically with string creation:

``` text
SET key value EX 300
```

Check:

``` text
TTL key
```

Possible results include:

``` text
nonnegative integer -> seconds remaining (0 is possible before expiration)
-1               -> key exists without expiration
-2               -> key does not exist
```

------------------------------------------------------------------------

## 29. Avoid Accidental Persistent Cache Keys

A cache key that was intended to expire but has:

``` text
TTL key
```

return:

``` text
-1
```

can contribute to long-term memory growth. SET ordinarily clears existing TTL; supply EX/PX or supported KEEPTTL deliberately (Redis 6.0+). HSET, LPUSH and INCR preserve the TTL of an existing key but may create a persistent key after expiry. Separate creation and EXPIRE can be interrupted; design an atomic single-key transaction/script for strict expiration invariants, checking errors and version support. EXPIRE returns 1 when applied, 0 when the key is absent or condition fails. Eviction under memory pressure is distinct from expiration.

Production cache validation should check:

``` text
expected TTL present
unexpected persistent keys
expiration distribution
```

------------------------------------------------------------------------

## 30. TTL by Data Semantics

Example conceptual policy:

``` text
static reference data      -> long TTL
product pricing            -> moderate TTL
user session               -> session-driven TTL
rapidly changing status    -> short TTL
negative cache             -> short TTL
```

Do not set all keys to:

``` text
300 seconds
```

simply because one tutorial used that value.

------------------------------------------------------------------------

## 31. TTL Jitter

If millions of keys are created simultaneously with exactly:

``` text
TTL = 3600
```

many can expire around the same time.

This can cause:

``` text
cache misses
source database spike
cache stampede
```

Applications can add controlled TTL jitter.

Conceptually:

``` text
base TTL = 3600
jitter   = ±300
```

This example gives 3,300–3,900 seconds. If freshness must not exceed 3,600 seconds, use negative-only jitter (for example 3,300–3,600). TTL alone does not guarantee freshness: invalidation, authorization and source load matter.

------------------------------------------------------------------------

# Part 11 --- Memory-Aware Modeling

## 32. Redis Memory Is Not Just Payload Size

A logical value:

``` text
100 bytes
```

does not necessarily consume exactly:

``` text
100 bytes
```

Redis memory includes overhead related to:

``` text
key object
value object
data structure
allocator
metadata
encoding
fragmentation
replication
platform/database architecture
```

Measure real workloads. Per-key allocations, dataset memory, process RSS/fragmentation, database replica/index consumption, client/persistence buffers and node/platform headroom have different scopes. Avoid double-counting overhead.

------------------------------------------------------------------------

## 33. Inspect Key Memory

Use:

``` text
MEMORY USAGE <key>
```

Example:

``` text
MEMORY USAGE tutorial:chapter03:product:str1
```

Result:

``` text
<number of bytes>
```

MEMORY USAGE reports key/value memory allocations, not total cluster RAM or replica usage. For nested structures it estimates from samples (default 5); SAMPLES 0 traverses all members and can be expensive. Missing keys return nil. Compare equivalent models and configurations (Active-Active has additional CRDT overhead).

Do not extrapolate an entire production capacity plan from one tiny
sample.

------------------------------------------------------------------------

## 34. Inspect Object Encoding

Where permitted:

``` text
OBJECT ENCODING <key>
```

Redis can use different internal encodings depending on:

``` text
type
size
member count
value sizes
Redis version
```

Examples include int/embstr/raw strings, listpack and hashtable for eligible collections. Encodings and thresholds depend on engine/configuration; never tune production to match tutorial output. Internal encoding is an implementation detail.

Do not build application correctness around a specific encoding.

------------------------------------------------------------------------

## 35. Compare String and Hash Memory

Create string:

``` text
SET tutorial:chapter03:product:str1 '{"name":"Keyboard","price":"49.99","stock":"25","category":"accessories"}'
```

Create hash:

``` text
HSET tutorial:chapter03:product:hash name "Keyboard" price "49.99" stock "25" category "accessories"
```

Measure:

``` text
MEMORY USAGE tutorial:chapter03:product:string
MEMORY USAGE tutorial:chapter03:product:hash
```

For a fair test compare equivalent values, matched key lengths, TTL, cardinality, engine/configuration and representative access patterns. The result can differ based on Redis version and internal encoding.

The lesson is:

> Measure realistic representative objects rather than relying on
> folklore such as "hashes always use less memory."

------------------------------------------------------------------------

# Part 12 --- Big Keys

## 36. What Is a Big Key?

A big key is a key whose value or collection is operationally large.

Examples:

``` text
huge string
hash with millions of fields
list with millions of elements
set with millions of members
sorted set with millions of members
very large stream
```

There is no universal byte/member threshold for every workload.

Impact depends on:

``` text
command
CPU
network
memory
latency SLO
replication
migration
backup
failure recovery
```

------------------------------------------------------------------------

## 37. Why Big Keys Are Dangerous

Potential impact:

``` text
long command execution
large network responses
CPU spikes
memory spikes
slow deletion
replication overhead
shard migration overhead
backup/recovery overhead
latency outliers
```

Example:

``` text
HGETALL gigantic-hash
```

can return an enormous response.

Avoid designing APIs that require retrieving an unbounded structure in
one command.

------------------------------------------------------------------------

## 38. Safer Collection Inspection

For large collections prefer incremental iteration where appropriate:

``` text
HSCAN
SSCAN
ZSCAN
SCAN
```

rather than requesting everything at once.

Example:

``` text
HSCAN myhash 0 COUNT 100
```

COUNT is a hint, not an exact guarantee; compact collections can return all entries in one reply. Use appropriate bounded ranges for lists and streams (LRANGE or XRANGE COUNT). Even incremental iteration consumes CPU/network resources; pace and monitor it.

------------------------------------------------------------------------

# Part 13 --- Hot Keys

## 39. What Is a Hot Key?

A hot key receives a disproportionate share of operations.

Example:

``` text
homepage:global-config
```

may receive:

``` text
100,000 GETs/sec
```

while most keys receive almost none.

Even a tiny key can be operationally hot.

Therefore:

``` text
big key != hot key
```

A key can be:

``` text
big but cold
small but hot
big and hot
neither
```

------------------------------------------------------------------------

## 40. Why Hot Keys Matter

A key maps to a shard.

Extreme traffic concentration can therefore concentrate CPU/work on one
shard.

Symptoms may include:

``` text
one shard CPU high
other shards low
database average looks acceptable
latency increases
```

This is why average database CPU alone can hide skew.

Hot-key investigation is covered deeply in the performance section.

------------------------------------------------------------------------

# Part 14 --- Cardinality

## 41. Key Cardinality

Cardinality means how many keys or members exist.

Questions to ask before launch:

``` text
How many customers?
How many keys per customer?
How many tenants?
How many collection members?
How fast does the count grow?
What expires?
What never expires?
```

Example:

``` text
2 million users
× 20 cache keys/user
=
40 million potential keys
```

Key naming is therefore also capacity planning.

------------------------------------------------------------------------

## 42. Collection Cardinality

Suppose:

``` text
user:all-sessions
```

is one Set containing every session ID.

At large scale this becomes one enormous key.

An alternative design may partition by:

``` text
tenant
time window
region
bucket
```

depending on access requirements.

Do not partition blindly; design from the queries/operations the
application needs.

------------------------------------------------------------------------

# Part 15 --- Safe Keyspace Inspection

## 43. Avoid `KEYS *` in Production

This command:

``` text
KEYS *
```

scans the keyspace synchronously and can be disruptive on large
databases.

Do not use it as a routine production inventory command.

Prefer:

``` text
SCAN 0
```

Example:

``` text
SCAN 0 MATCH 'catalog:*' COUNT 100
```

Continue using the returned cursor until:

``` text
cursor = 0
```

------------------------------------------------------------------------

## 44. `SCAN` Is Incremental

Example response:

``` text
1) "42"
2) 1) "catalog:product:1001"
   2) "catalog:product:1002"
```

Continue:

``` text
SCAN 42 MATCH 'catalog:*' COUNT 100
```

until cursor returns:

``` text
0
```

Important:

-   `COUNT` is a hint.
- Results may contain duplicates, and an empty page with a nonzero cursor is not completion. A full iteration is O(N) and is not a point-in-time snapshot; changes during it may or may not appear.
- Standard Redis Software proprietary clustering (OSS Cluster API disabled) scans across database shards through the endpoint; with OSS Cluster API enabled, SCAN/DBSIZE applies to the current shard, so use supported per-primary traversal and deduplicate results. Verify the deployed product/mode, including Active-Active scope.
- MATCH filters returned keys, not a guarantee of work restricted to that prefix. Use modest COUNT, pacing and a stop condition, especially in production; never automate deletion based solely on scan output.

------------------------------------------------------------------------

# Part 16 --- Type Mismatch

## 45. `WRONGTYPE`

Create:

``` text
HSET tutorial:chapter03:type-test name Alice
```

Then:

``` text
GET tutorial:chapter03:type-test
```

Expected:

``` text
WRONGTYPE Operation against a key holding the wrong kind of value
```

Troubleshoot:

``` text
TYPE tutorial:chapter03:type-test
```

Expected:

``` text
hash
```

Then use:

``` text
HGETALL tutorial:chapter03:type-test
```

------------------------------------------------------------------------

## 46. Why Type Mismatches Happen

Common causes:

``` text
two services reuse same key namespace
application deployment changes model
old cache keys survive deployment
manual testing writes wrong type
missing key version
environment collision
```

Prevention:

``` text
clear ownership
namespaces
schema/key versioning
TTL
deployment compatibility
tests
```

------------------------------------------------------------------------

# Hands-On Lab --- Model a Product Cache

## 47. Lab Goal

You will:

1.  Build string and hash models.
2.  Create a list.
3.  Create a set.
4.  Create a sorted set.
5.  Create a stream.
6.  Apply TTLs.
7.  Inspect types.
8.  Inspect cardinality.
9.  Compare memory.
10. inspect internal encoding.
11. reproduce `WRONGTYPE`.
12. use `SCAN`.
13. test versioned keys.
14. clean up safely.

Use only an authorized, disposable non-production database. Do not perform the write exercises, failure injection, or cleanup against production, a shared cache, or a live service dependency.

------------------------------------------------------------------------

## 48. Lab Namespace

Run the lab only against a dedicated, disposable, standard proxied Redis Software test database (OSS Cluster API disabled, not Active-Active). Use scoped test credentials and establish the TLS-verified Bash connection helper redis_cli and verify_tls from [Chapter 02, Section 38](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables). Confirm the exact endpoint, engine version and approved command scope. Verify TLS and PING before proceeding:

``` bash
verify_tls && redis_cli PING
```

Only if both succeed and you have confirmed the disposable target and authorization, start a **new run**. The local flag and prefix are safeguards, not authorization boundaries. Keep the original Bash session and confirmed key list until cleanup.

``` bash
export LAB_WRITES_APPROVED=yes
RUN_ID="$(openssl rand -hex 16)"
[[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || { echo "Invalid run ID"; exit 1; }
LAB_PREFIX="tutorial:chapter03:$RUN_ID"
LAB_KEYS=()
printf 'Isolated namespace: %s\n' "$LAB_PREFIX"

lab_scope() {
  if [[ "$LAB_WRITES_APPROVED" != yes ||
        ! "$LAB_PREFIX" =~ ^tutorial:chapter03:[0-9a-f]{32}$ ||
        "$1" != "$LAB_PREFIX:"* ]]; then
    echo "Write scope not approved or invalid namespace" >&2
    return 1
  fi
}

lab_call() {
  lab_scope "$2" || return 1
  redis_cli "$@"
}

lab_create() {
  local expected="$1"
  shift
  local command="$1" key="$2" exists reply expiry
  lab_scope "$key" || return 1
  exists="$(redis_cli EXISTS "$key")" || return 1
  if [[ "$exists" != 0 ]]; then
    echo "Key already exists; stop and investigate" >&2
    return 1
  fi
  reply="$(lab_call "$@")" || return 1
  if [[ "$expected" == stream-id ]]; then
    [[ "$reply" =~ ^[0-9]+-[0-9]+$ ]] || return 1
  elif [[ "$reply" != "$expected" ]]; then
    echo "Unexpected creation response; stop" >&2
    return 1
  fi
  LAB_KEYS+=("$key")
  printf '%s\n' "$reply"
  # For collection creation, apply key-level expiration immediately.
  # SET examples explicitly include NX EX except the missing-TTL exercise.
  if [[ "$command" != SET ]]; then
    expiry="$(lab_call EXPIRE "$key" 1800)" || return 1
    [[ "$expiry" == 1 ]] || return 1
  fi
}

lab_owned() {
  local requested="$1" key
  for key in "${LAB_KEYS[@]}"; do
    [[ "$key" == "$requested" ]] && return 0
  done
  return 1
}

lab_change() {
  local key="$2" exists
  lab_scope "$key" || return 1
  lab_owned "$key" || { echo "Key not confirmed owned by this run" >&2; return 1; }
  exists="$(redis_cli EXISTS "$key")" || return 1
  [[ "$exists" == 1 ]] || { echo "Key expired or absent; stop" >&2; return 1; }
  lab_call "$@"
}
```

This relies on an exclusive random namespace and dedicated test database. The EXISTS check and collection creation/EXPIRE operations are not atomic general-purpose ownership or lifecycle mechanisms; SET uses NX plus EX for collision protection and atomic TTL, and a confirmed collection key is recorded before its separate expiry is applied. If a command times out, errors or returns an unexpected result, stop; reconcile the exact run key before cleanup or retry. A write with ambiguous outcome must not be blindly retried. Expired keys must not be recreated implicitly by continuing the lab. Run each block only after its prerequisite succeeds; skip all writes/failure injections on production.

------------------------------------------------------------------------

## 49. Lab 1 --- String Object

Create one representative string object with a 30-minute expiry, then inspect it:

``` bash
lab_create OK SET "$LAB_PREFIX:product:1001:str:v1" \
  '{"name":"Keyboard","price":"49.99","stock":"25","category":"accessories"}' NX EX 1800 &&
redis_cli GET "$LAB_PREFIX:product:1001:str:v1" &&
redis_cli TYPE "$LAB_PREFIX:product:1001:str:v1" &&
redis_cli TTL "$LAB_PREFIX:product:1001:str:v1" &&
redis_cli STRLEN "$LAB_PREFIX:product:1001:str:v1" &&
redis_cli MEMORY USAGE "$LAB_PREFIX:product:1001:str:v1"
```

Expected: the serialized JSON, string type, nonnegative TTL before expiration, byte length, and allocated memory bytes. Record actual measured values; the stock/price representations are strings here so the logical data can be compared with the hash model.

------------------------------------------------------------------------

## 50. Lab 2 --- Hash Object

Create an equivalent hash under a distinct, equal-length key. The helper applies a key TTL after successful creation.

``` bash
lab_create 4 HSET "$LAB_PREFIX:product:1001:map:v1" \
  name Keyboard price 49.99 stock 25 category accessories &&
redis_cli TYPE "$LAB_PREFIX:product:1001:map:v1" &&
redis_cli HGETALL "$LAB_PREFIX:product:1001:map:v1" &&
redis_cli HLEN "$LAB_PREFIX:product:1001:map:v1" &&
redis_cli TTL "$LAB_PREFIX:product:1001:map:v1" &&
redis_cli MEMORY USAGE "$LAB_PREFIX:product:1001:map:v1"
```

Expected: hash, four fields, expiring TTL and measured memory. Compare the initial memory to Section 49 before modifying the data. Then update only stock:

``` bash
lab_change HSET "$LAB_PREFIX:product:1001:map:v1" stock 24 &&
redis_cli HGET "$LAB_PREFIX:product:1001:map:v1" stock &&
redis_cli TTL "$LAB_PREFIX:product:1001:map:v1"
```

Expected: HSET 0 (existing field), stock 24, and preserved/decreasing TTL. The hash model does not require reserializing the entire object.

------------------------------------------------------------------------

## 51. Lab 3 --- Counter

``` bash
lab_create OK SET "$LAB_PREFIX:product:1001:views" 0 NX EX 1800 &&
lab_change INCR "$LAB_PREFIX:product:1001:views" &&
lab_change INCR "$LAB_PREFIX:product:1001:views" &&
lab_change INCRBY "$LAB_PREFIX:product:1001:views" 5 &&
redis_cli GET "$LAB_PREFIX:product:1001:views" &&
redis_cli TTL "$LAB_PREFIX:product:1001:views"
```

Expected increments: 1, 2, 7; final value 7 and an expiring TTL. If an increment times out or the key expires, stop instead of retrying and incrementing twice.

------------------------------------------------------------------------

## 52. Lab 4 --- Bounded Recent-Views List

``` bash
lab_create 4 LPUSH "$LAB_PREFIX:recent-products" 1001 1002 1003 1004 &&
lab_change LTRIM "$LAB_PREFIX:recent-products" 0 2 &&
redis_cli LRANGE "$LAB_PREFIX:recent-products" 0 2 &&
redis_cli LLEN "$LAB_PREFIX:recent-products"
```

Expected: LTRIM OK; values 1004, 1003, 1002 and length 3. This sequential disposable lab demonstrates the bound, not an atomic production append-and-trim implementation.

------------------------------------------------------------------------

## 53. Lab 5 --- Product Tags Set

``` bash
lab_create 3 SADD "$LAB_PREFIX:product:1001:tags" electronics accessories keyboard &&
redis_cli SISMEMBER "$LAB_PREFIX:product:1001:tags" keyboard &&
redis_cli SCARD "$LAB_PREFIX:product:1001:tags" &&
redis_cli SMEMBERS "$LAB_PREFIX:product:1001:tags"
```

Expected membership 1, cardinality 3, and the three members in no guaranteed order. Full enumeration is safe here because this test has only three members.

------------------------------------------------------------------------

## 54. Lab 6 --- Leaderboard Sorted Set

On engines before Redis 6.2, replace `ZRANGE ... REV WITHSCORES` with the equivalent `ZREVRANGE key 0 2 WITHSCORES` before running.

``` bash
lab_create 3 ZADD "$LAB_PREFIX:product:views" 150 1001 275 1002 90 1003 &&
redis_cli ZRANGE "$LAB_PREFIX:product:views" 0 2 REV WITHSCORES &&
lab_change ZINCRBY "$LAB_PREFIX:product:views" 25 1001 &&
redis_cli ZSCORE "$LAB_PREFIX:product:views" 1001 &&
redis_cli ZCARD "$LAB_PREFIX:product:views"
```

Expected initial descending order: 1002 (275), 1001 (150), 1003 (90); updated score 175, cardinality 3. Never retry an ambiguous ZINCRBY.

------------------------------------------------------------------------

## 55. Lab 7 --- Stream

``` bash
lab_create stream-id XADD "$LAB_PREFIX:events" MAXLEN '~' 1000 '*' type product_view product_id 1001 &&
lab_change XADD "$LAB_PREFIX:events" MAXLEN '~' 1000 '*' type product_view product_id 1002 &&
redis_cli XLEN "$LAB_PREFIX:events" &&
redis_cli XRANGE "$LAB_PREFIX:events" - + COUNT 10 &&
redis_cli TTL "$LAB_PREFIX:events"
```

Expected: two generated entry IDs, length 2, both entries in ascending ID order, and an expiring TTL. Quote the wildcard and trim marker in Bash. Key TTL is suitable for this disposable lab; production stream retention must be based on consumer lag and replay, rather than expiring the whole stream without considering its groups.

------------------------------------------------------------------------

## 56. Lab 8 --- Compare Types

``` bash
for suffix in product:1001:str:v1 product:1001:map:v1 recent-products product:1001:tags product:views events; do
  printf '%s: ' "$suffix"
  redis_cli TYPE "$LAB_PREFIX:$suffix" || break
done
```

Expected string, hash, list, set, zset, stream in that order. A none reply indicates a missing/expired key; stop and record it rather than silently recreating data.

------------------------------------------------------------------------

## 57. Lab 9 --- Compare Memory

The first two keys hold equivalent logical fields except the stock update in Section 50; use the initial pre-update measurement for a controlled comparison, or compare again with matching values in a fresh approved run.

``` bash
for suffix in product:1001:str:v1 product:1001:map:v1 recent-products product:1001:tags product:views events; do
  printf '%s: ' "$suffix"
  redis_cli MEMORY USAGE "$LAB_PREFIX:$suffix" || break
done
```

| Key suffix | Type | Logical size/cardinality | Measured bytes |
| --- | --- | --- | --- |
| product:1001:str:v1 | string | STRLEN | Pending |
| product:1001:map:v1 | hash | HLEN = 4 | Pending |
| recent-products | list | LLEN = 3 | Pending |
| product:1001:tags | set | SCARD = 3 | Pending |
| product:views | zset | ZCARD = 3 | Pending |
| events | stream | XLEN = 2 | Pending |

Results vary by configuration. Distinguish bytes allocated for a key, samples for nested types, and total database/process/node memory. Never infer an entire production sizing target from this tiny sample.

------------------------------------------------------------------------

## 58. Lab 10 --- Inspect Encoding

``` bash
for suffix in product:1001:str:v1 product:1001:map:v1 recent-products product:1001:tags product:views events; do
  printf '%s: ' "$suffix"
  redis_cli OBJECT ENCODING "$LAB_PREFIX:$suffix" || break
done
```

Record actual results; skip and document if the release or scoped ACL does not permit inspection. Encoding is not an application contract; do not change configuration to match an example.

------------------------------------------------------------------------

## 59. Lab 11 --- Type Mismatch

Use the confirmed hash from Section 50, only if still present. Its TYPE should be hash:

``` bash
redis_cli TYPE "$LAB_PREFIX:product:1001:map:v1"
# Only after confirming hash:
redis_cli GET "$LAB_PREFIX:product:1001:map:v1"
```

Expected: WRONGTYPE (a deliberate negative test, with nonzero CLI exit status when -e is supported). The correct read is:

``` bash
redis_cli HGET "$LAB_PREFIX:product:1001:map:v1" stock
```

Do not issue SET to correct this mismatch: it would replace the existing hash with a string.

------------------------------------------------------------------------

## 60. Lab 12 --- Versioned Cache

``` bash
lab_create OK SET "$LAB_PREFIX:product:2001:v1" '{"name":"Monitor","schema":1}' NX EX 1800 &&
lab_create OK SET "$LAB_PREFIX:product:2001:v2" '{"name":"Monitor","schema":2,"currency":"USD"}' NX EX 1800 &&
redis_cli GET "$LAB_PREFIX:product:2001:v1" &&
redis_cli GET "$LAB_PREFIX:product:2001:v2"
```

Both versions coexist with expiry, allowing a deployment to migrate keys without overwriting the previous representation. Account for peak overlap and compatibility.

------------------------------------------------------------------------

## 61. Lab 13 --- Safe Namespace Scan

This read-only example uses the standard proxied Redis Software test topology described in Section 48. Scan only the run namespace, use a small count hint, and stop after at most 20 pages for this exercise:

``` bash
cursor=0
scan_complete=no
for ((page=1; page<=20; page++)); do
  reply="$(redis_cli SCAN "$cursor" MATCH "$LAB_PREFIX:*" COUNT 100)" || break
  cursor="$(printf '%s\n' "$reply" | head -n 1)"
  [[ "$cursor" =~ ^[0-9]+$ ]] || { echo "Unexpected cursor"; break; }
  printf '%s\n' "$reply" | tail -n +2
  if [[ "$cursor" == 0 ]]; then scan_complete=yes; break; fi
  sleep 0.1
done
printf 'Scan complete: %s; last cursor: %s\n' "$scan_complete" "$cursor"
```

A returned cursor of 0 after a successful response means iteration finished; if the page budget or an error stops the loop earlier, results are partial. Even a scoped scan can return duplicates or empty pages; do not treat it as an ownership inventory, a snapshot, or deletion authorization. For sharded OSS Cluster API mode, use a supported cluster-aware per-primary traversal rather than this endpoint scan. Never substitute KEYS *.

------------------------------------------------------------------------

## 62. Lab 14 --- TTL Audit

``` bash
for key in "${LAB_KEYS[@]}"; do
  printf '%s: ' "$key"
  redis_cli TTL "$key" || break
done
```

Record results. TTL -1 is persistent and must be reviewed against the data lifecycle; -2 means absent, possibly from expiry or eviction. The observed value should be nonnegative before expiry. Do not automatically expire keys outside the confirmed lab namespace.

------------------------------------------------------------------------

# Failure Injection

## 63. Failure 1 --- Wrong Type

Section 59 reproduces a WRONGTYPE error on an isolated hash. Confirm the key type, correct command, schema version and ownership. If the key has expired, do not overwrite or recreate it blindly. See Section 67 for production triage.

------------------------------------------------------------------------

## 64. Failure 2 --- Missing TTL

Only in the disposable lab, intentionally create one short-lived-in-practice test key without a TTL; immediately correct it after observing the missing expiry.

``` bash
lab_create OK SET "$LAB_PREFIX:no-ttl" test NX &&
redis_cli TTL "$LAB_PREFIX:no-ttl" &&
lab_change EXPIRE "$LAB_PREFIX:no-ttl" 300 &&
redis_cli TTL "$LAB_PREFIX:no-ttl"
```

Expected: -1 before EXPIRE, 1 from EXPIRE, and 0–300 seconds afterward. If interrupted, the confirmed test key must be explicitly cleaned up; do not leave the persistent marker. A successful write is not evidence of expiration.

------------------------------------------------------------------------

## 65. Failure 3 --- Namespace Collision

Simulate schema disagreement with one isolated key:

``` bash
lab_create OK SET "$LAB_PREFIX:collision" string NX EX 1800 &&
redis_cli TYPE "$LAB_PREFIX:collision"
```

Only after confirming string type, run this deliberately invalid command:

``` bash
lab_change HSET "$LAB_PREFIX:collision" field value
```

Expected: WRONGTYPE. The Redis string remains intact; verify using `redis_cli GET "$LAB_PREFIX:collision"`. Fix namespace and schema ownership rather than overwriting the key. This is not a production failure-injection procedure.

------------------------------------------------------------------------

## 66. Failure 4 --- Unbounded Collection Design Review

Do **not** create millions of elements.

Instead inspect this proposed design:

``` text
all-users:sessions
```

Questions:

``` text
Could it grow forever?
What is expected maximum cardinality?
Can old members be removed?
Does one operation retrieve the entire set?
Can it be partitioned safely?
```

Failure injection does not need to damage a database to teach an
operational failure mode.

------------------------------------------------------------------------

# Troubleshooting

## 67. Application Reports `WRONGTYPE`

Run:

``` text
TYPE <key>
```

Then identify:

``` text
expected application type
actual Redis type
key owner
deployment/version
TTL
creation path
```

Do not delete the key immediately in production without understanding
impact.

------------------------------------------------------------------------

## 68. Memory Growth

Investigate:

``` text
key count growth
persistent keys
TTL distribution
large values
large collections
streams
unexpected namespaces
application deployment
traffic growth
```

Useful commands may include:

``` text
DBSIZE
INFO memory
SCAN
MEMORY USAGE <key>
TYPE <key>
TTL <key>
```

Avoid running expensive broad diagnostics blindly during an incident.

------------------------------------------------------------------------

## 69. One Key Uses Large Memory

Identify:

``` text
TYPE <key>
MEMORY USAGE <key>
```

Then use type-specific cardinality:

``` text
String     -> STRLEN
Hash       -> HLEN
List       -> LLEN
Set        -> SCARD
Sorted Set -> ZCARD
Stream     -> XLEN
```

This gives both memory and logical size context.

------------------------------------------------------------------------

## 70. One Shard Is Hot

Potential causes include:

``` text
hot key
skewed key distribution
large expensive commands
application traffic pattern
collection design
```

Do not conclude:

``` text
need more nodes
```

before checking workload distribution.

A single hot key can remain concentrated even in a large cluster.

------------------------------------------------------------------------

## 71. Cache Keeps Growing

Check for:

``` text
missing TTL
TTL accidentally removed
new key version without expiration
old versions not expiring
unbounded collection
stream growth
higher traffic/cardinality
negative cache without TTL
```

Capacity problems often originate in data-model behavior rather than
infrastructure alone.

------------------------------------------------------------------------

# Production Data-Model Review

## 72. Review Template

Before approving a new Redis use case, document:

``` text
Service:
Owner:
Database:
Use case:
Source of truth:
Expected key count:
Peak key count:
Expected value size:
Maximum value size:
Data type:
Collection cardinality:
TTL:
TTL jitter:
Write rate:
Read rate:
Hot-key risk:
Big-key risk:
Persistence required:
Replication required:
Recovery method:
Sensitive data:
Key namespace:
Schema version:
```

------------------------------------------------------------------------

## 73. Estimate Dataset

Example of measured primary-key footprint (decimal GB):

``` text
5,000,000 keys × 700 measured bytes/key = 3,500,000,000 bytes
= 3.5 GB ≈ 3.26 GiB
One replica per primary: approximately 7.0 GB ≈ 6.52 GiB
Illustrative 20% growth: 7.0 × 1.20 = 8.4 GB
At an illustrative 75% target utilization: 8.4 / 0.75 = 11.2 GB
```

Redis Software database memory limits include primary and replica shards; one replica approximately doubles the dataset footprint. Do not multiply by shard count again if the original measurement already covers the entire primary dataset. The 11.2 GB is a simplified example before any additional separately measured overhead, not a production quota recommendation. Include measured key/value allocation, index/CRDT overhead, buffers and workload growth without counting the same bytes twice. Validate database quota accounting, process RSS, fragmentation, platform services, persistence/recovery overhead, placement/failure-domain capacity and node headroom independently; provider-specific tiering may separate RAM and total dataset capacity. Model the peak workload and failed-node scenario rather than sizing from averages alone.

------------------------------------------------------------------------

## 74. Design for Deletion

Every persistent or long-lived structure needs a lifecycle.

Ask:

``` text
Who deletes it?
When?
By TTL?
By explicit DEL?
By trimming?
By application lifecycle?
```

"No one knows" is a production risk.

------------------------------------------------------------------------

## 75. Design for Schema Change

Before launch ask:

``` text
What happens when fields change?
Can old clients read new values?
Can new clients read old values?
Will we version keys?
Will old keys expire?
```

Redis has no automatic application schema migration for arbitrary cached
payloads.

The application owns that compatibility.

------------------------------------------------------------------------

# Operational Runbook

## 76. Runbook --- Suspected Big Key

``` text
1. Record database and incident timestamp.
2. Identify candidate key safely.
3. Run TYPE on the key.
4. Run MEMORY USAGE on the key.
5. Run type-specific cardinality/size command.
6. Identify commands executed against the key.
7. Check latency impact.
8. Check shard CPU.
9. Check network response sizes.
10. Check replication/migration impact.
11. Determine application ownership.
12. Avoid blindly deleting production data.
13. Design split/bound/expire/remodel remediation.
14. Validate remediation in non-production.
```

------------------------------------------------------------------------

## 77. Runbook --- Unexpected Memory Growth

``` text
1. Confirm database memory trend.
2. Confirm key-count trend.
3. Identify new namespaces/deployments.
4. Sample TTL behavior safely.
5. Look for persistent cache keys.
6. Identify large structures.
7. Check stream/list/set/zset growth.
8. Check average value-size changes.
9. Check traffic/cardinality changes.
10. Check eviction behavior.
11. Identify owning service.
12. Correct lifecycle/model before simply increasing memory.
13. Validate memory trend after remediation.
```

------------------------------------------------------------------------

## 78. Runbook --- Type Mismatch Incident

``` text
1. Capture exact WRONGTYPE error.
2. Capture key name safely.
3. Run TYPE.
4. Identify expected type.
5. Identify application owner.
6. Check recent deployment.
7. Check key version.
8. Check TTL.
9. Determine whether old/new code paths overlap.
10. Do not overwrite production key blindly.
11. Correct namespace/schema compatibility.
12. Validate with representative requests.
```

------------------------------------------------------------------------

# Cleanup

## 79. Lab Cleanup

Clean up only keys whose creation was confirmed in this run. Do not use SCAN output as a deletion list. Verify the original endpoint and namespace before applying the local guard, and use single-key deletion to avoid cross-slot restrictions.

``` bash
printf 'Cleanup: %s on %s:%s\n' "$LAB_PREFIX" "$REDIS_HOST" "$REDIS_PORT"
for key in "${LAB_KEYS[@]}"; do
  lab_call DEL "$key" || break
done
for key in "${LAB_KEYS[@]}"; do
  printf '%s: ' "$key"
  redis_cli EXISTS "$key" || break
done
unset REDISCLI_AUTH REDIS_PASSWORD LAB_WRITES_APPROVED
unset -f lab_scope lab_call lab_create lab_owned lab_change redis_cli verify_tls
```

Expected EXISTS 0 for every confirmed key. DEL returns 0 for a key already expired. If any attempt fails, retain the original run prefix/key list and reconcile ambiguity with the approved test owner before further action. Re-establish the Chapter 02 TLS helper and scoped credentials if further approved inspection is necessary. If shell state was lost, never assume all keys under a broad prefix are yours; use exact run evidence. No FLUSHDB, FLUSHALL, broad wildcard deletion or unbounded key scans. Do not delete shared certificates or other credentials.

------------------------------------------------------------------------

# Acceptance

## 80. Validation Questions

You should be able to answer:

1.  When is a Redis string appropriate?
2.  When is a hash preferable?
3.  Is serialized JSON stored with `SET` a native Redis JSON object?
4.  Why are lists dangerous if allowed to grow indefinitely?
5.  What problem does a Set solve?
6.  What problem does a Sorted Set solve?
7.  How is a Stream different from a simple List?
8.  Why should collection cardinality be bounded?
9.  Why should sensitive information be avoided in key names?
10. Why can multi-tenant applications require tenant identifiers in
    keys?
11. Why are key prefixes not security boundaries?
12. What does `TTL = -1` mean?
13. Why can identical TTLs cause a cache-expiration wave?
14. What does `MEMORY USAGE` tell you?
15. Why should you not assume hashes always consume less memory than
    strings?
16. What is a big key?
17. What is a hot key?
18. Can a small key be hot?
19. Why can one hot key create shard-level CPU imbalance?
20. Why should `SCAN` generally be preferred over `KEYS *` for
    production keyspace iteration?
21. What causes `WRONGTYPE`?
22. Why is key versioning useful?
23. Why must data lifecycle be part of data-model design?

------------------------------------------------------------------------

## 81. Hands-On Acceptance Checklist

Record the test date, Redis Software and database engine versions, database topology, test endpoint identifier (not credentials), operator, observed results and cleanup evidence. Mark items passed only after executing them; document skipped or unsupported commands. This documentation review does not imply laboratory acceptance.

-   [ ] Created a string object.
-   [ ] Created a hash object.
-   [ ] Updated an individual hash field.
-   [ ] Created an atomic counter.
-   [ ] Created and bounded a list.
-   [ ] Created a Set.
-   [ ] Created a Sorted Set.
-   [ ] Created a Stream.
-   [ ] Verified all key types.
-   [ ] Applied TTLs.
-   [ ] Audited TTL values.
-   [ ] Used `MEMORY USAGE`.
-   [ ] Compared string/hash memory.
-   [ ] Inspected object encoding where permitted.
-   [ ] Reproduced `WRONGTYPE`.
-   [ ] Diagnosed the mismatch with `TYPE`.
-   [ ] Created versioned cache keys.
-   [ ] Used `SCAN` for namespace inspection.
-   [ ] Created and corrected a missing-TTL example.
-   [ ] Reviewed an unbounded-collection anti-pattern.
-   [ ] Cleaned up only tutorial keys.

------------------------------------------------------------------------

## 82. Production Acceptance Checklist

Before approving a Redis data model:

-   [ ] Service ownership documented.
-   [ ] Key namespace documented.
-   [ ] Data type justified.
-   [ ] Expected key cardinality documented.
-   [ ] Maximum collection cardinality documented.
-   [ ] Expected value size measured.
-   [ ] Maximum value size considered.
-   [ ] TTL policy documented.
-   [ ] TTL jitter considered.
-   [ ] Persistent-key lifecycle documented.
-   [ ] Big-key risk reviewed.
-   [ ] Hot-key risk reviewed.
-   [ ] Tenant/security dimensions reviewed.
-   [ ] Sensitive data excluded from key names where possible.
-   [ ] Schema/versioning strategy documented.
-   [ ] Source of truth documented.
-   [ ] Recovery behavior documented.
-   [ ] Memory impact measured with representative data.
-   [ ] Production capacity headroom considered.

------------------------------------------------------------------------

## 83. Key Takeaways

1.  Redis data modeling directly affects memory, latency, CPU, and
    operability.
2.  Strings are ideal for many whole-object cache patterns.
3.  Hashes support field-level access and updates.
4.  Lists, Sets, Sorted Sets, and Streams solve different problems and
    should not be treated interchangeably.
5.  Serialized JSON stored with `SET` remains a Redis string.
6.  Key names should communicate ownership and identity without exposing
    secrets.
7.  Every dimension that changes a cached result may need to participate
    in cache identity.
8.  TTL is part of the data model, not an afterthought.
9.  Unbounded collections eventually become operational problems.
10. Measure memory with representative data instead of relying on
    assumptions.
11. Big keys and hot keys are different failure modes.
12. One hot key can overload one shard even when database-wide averages
    look healthy.
13. `SCAN` is the normal safer approach for incremental keyspace
    iteration.
14. `WRONGTYPE` usually indicates application/schema disagreement, not
    Redis corruption.
15. Every Redis structure needs an ownership, lifecycle, capacity, and
    recovery plan.

------------------------------------------------------------------------

## 84. References

Validate production behavior against the Redis documentation version
appropriate for your deployed Redis Enterprise / Redis Software release.

-   [Redis data types](https://redis.io/docs/latest/develop/data-types/)
-   [Strings](https://redis.io/docs/latest/develop/data-types/strings/)
-   [Keyspace and expiration](https://redis.io/docs/latest/develop/using-commands/keyspace/)
-   [SET](https://redis.io/docs/latest/commands/set/)
-   [INCR](https://redis.io/docs/latest/commands/incr/)
-   [EXPIRE](https://redis.io/docs/latest/commands/expire/)
-   [TTL](https://redis.io/docs/latest/commands/ttl/)
-   [HEXPIRE](https://redis.io/docs/latest/commands/hexpire/)
-   [LTRIM](https://redis.io/docs/latest/commands/ltrim/)
-   [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
-   [XADD](https://redis.io/docs/latest/commands/xadd/)
-   [JSON.SET](https://redis.io/docs/latest/commands/JSON.SET/)
-   [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
-   [OBJECT ENCODING](https://redis.io/docs/latest/commands/object-encoding/)
-   [SCAN](https://redis.io/docs/latest/commands/scan/)
-   [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
-   [Redis Software clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
-   [Redis Software memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
-   [Redis Software memory and performance](https://redis.io/docs/latest/operate/rs/databases/memory-performance/)
-   [UNLINK](https://redis.io/docs/latest/commands/unlink/)

------------------------------------------------------------------------

## Next Chapter

[Chapter 04 --- Redis Commands, Command Semantics & Safe Operations](04-redis-commands-command-semantics-safe-operations.md)

Chapter 04 will cover:

-   command categories
-   command complexity
-   atomic operations
-   conditional `SET`
-   multi-key operations
-   expiration semantics
-   safe deletion
-   `UNLINK` vs `DEL`
-   blocking commands
-   dangerous/expensive command awareness
-   administrative command restrictions
-   command troubleshooting
-   full command-safety lab
