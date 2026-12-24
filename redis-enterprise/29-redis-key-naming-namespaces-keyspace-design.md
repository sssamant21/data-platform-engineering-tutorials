# Chapter 29 — Redis Key Naming, Namespaces & Keyspace Design

[← Previous · 28](28-redis-serialization-compression-value-size-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 30 →](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Keyspace Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Key naming conventions, service/environment/tenant
namespaces, key-length measurement, versioned keys, TTL ownership, Redis
Cluster hash tags, slot-placement analysis, hot-slot prevention, safe
`SCAN`, bounded cleanup, migration, failure injection, observability,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis keys are part of the application's data model and operational
interface.

A key name affects:

``` text
ownership
discoverability
memory
cluster placement
migration
cleanup
incident response
multi-tenant isolation
observability
```

Poor keyspace design can create operational risk even when Redis itself
is healthy.

By the end, you should be able to:

-   Define consistent key naming conventions.
-   Build service and environment namespaces.
-   Include tenant/resource identity safely.
-   Understand key-length tradeoffs.
-   Version key formats.
-   Assign key ownership.
-   Define TTL ownership.
-   Use Redis Cluster hash tags intentionally.
-   Prevent accidental hot slots.
-   Discover keys safely with `SCAN`.
-   Avoid dangerous production cleanup patterns.
-   Migrate key formats safely.
-   Design operationally discoverable keyspaces.
-   Observe keyspace growth and distribution.
-   Inject keyspace failures.
-   Troubleshoot production incidents.
-   Build runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

A Redis key should answer:

``` text
Who owns this?
What does it represent?
Which version is it?
How long should it live?
How is it distributed?
How can it be found and removed safely?
```

A keyspace should be designed before millions of keys exist.

------------------------------------------------------------------------

# Part 1 --- Naming Convention

## 3. Basic Pattern

Redis keys are binary-safe. Colons are an application convention with no directory semantics. Adopt a grammar per namespace and publish examples with the owner, data type and expiry policy. The tenant-scoped cart example uses `<environment>:orders:tenant:<tenant_id>:cart:<version>:<cart_id>`. The key `lab:orders:tenant:500:cart:v1:1001` names one synthetic cart.

Shorter patterns elsewhere in the chapter illustrate individual dimensions. Use the full registered grammar in an application. Keep placement tags separate from the identity contract.

------------------------------------------------------------------------

# Part 2 --- Environment Namespace

## 4. Isolation

A distinct prefix reduces accidental collisions. It cannot stop a client with broad permissions from reading or overwriting another environment. Use separate databases, credentials and network controls according to the isolation requirement. Test denied access with the deployed ACL and proxy configuration. Never infer that permission to run SCAN limits discovery to a tenant's key pattern.

------------------------------------------------------------------------

# Part 3 --- Service Namespace

## 5. Ownership

Example:

``` text
billing:invoice:v1:9001
search:result:v3:abc123
identity:session:v2:xyz
```

A clear service namespace helps identify the owner during incidents.

------------------------------------------------------------------------

# Part 4 --- Domain / Object Type

## 6. Semantic Grouping

Include the object or function:

``` text
orders:cart:v1:1001
orders:checkout-lock:v1:1001
orders:rate-limit:v1:user:2001
```

Do not place unrelated semantics under indistinguishable key patterns.

------------------------------------------------------------------------

# Part 5 --- Tenant Namespace

## 7. Multi-Tenant Systems

Resolve the tenant from the authenticated principal and authorize the requested resource before a cache lookup. Include the tenant whenever identifiers or visibility are tenant-local. Test identical cart IDs in two tenants and verify that cross-tenant access is denied even if a caller knows the full key. Separate identity, access control and capacity isolation.

------------------------------------------------------------------------

# Part 6 --- User-Supplied Identifiers

## 8. Normalize Safely

Use a single typed key builder. The lab accepts bounded positive integers and fixed environment and version labels. Reject unexpected types before interpolation. A colon can introduce a field, braces can alter placement and wildcard characters can expand a discovery pattern.

For opaque strings define an unambiguous reversible encoding and byte limit. Reject oversized input before encoding and check the resulting key length. Avoid silently trimming or truncating identifiers. Keep raw secrets and personal identifiers out of key names.

------------------------------------------------------------------------

# Part 7 --- Sensitive Data

## 9. Key Names Are Operational Metadata

Avoid embedding:

``` text
passwords
access tokens
secrets
full sensitive records
```

Key names can appear in:

``` text
logs
debugging
monitoring
administrative tools
```

Use opaque identifiers where appropriate.

------------------------------------------------------------------------

# Part 8 --- Key Length

## 10. Tradeoff

Readable:

``` text
patient360:patient-demographics:v2:123456789
```

may be easier to operate than:

``` text
p:p:v2:123456789
```

but longer keys consume more memory.

Optimize only after measuring.

------------------------------------------------------------------------

# Part 9 --- Key-Length Memory

## 11. Fleet Effect

An extra 25 bytes across 100 million keys adds 2.5 billion raw bytes, about 2.33 GiB per complete copy. The allocator can round different key lengths into the same allocation class. Compare representative MEMORY USAGE samples with identical values and expiry settings. Include replicas, version overlap and headroom separately.

------------------------------------------------------------------------

# Part 10 --- Over-Abbreviation

## 12. Operational Cost

Keys such as:

``` text
a:b:c:123
```

may save bytes but make incidents harder.

Balance:

``` text
human readability
memory
standardization
```

------------------------------------------------------------------------

# Part 11 --- Versioned Keys

## 13. Schema Evolution

Example:

``` text
catalog:product:v1:1001
catalog:product:v2:1001
```

Versioning supports:

``` text
parallel migration
rollback
gradual cutover
```

------------------------------------------------------------------------

# Part 12 --- Version Position

## 14. Consistency

Choose one convention:

``` text
service:type:v2:id
```

and use it consistently.

Inconsistent placement makes discovery and cleanup harder.

------------------------------------------------------------------------

# Part 13 --- Cache Key Inputs

## 15. Deterministic Identity

Include every dimension that changes the authorized response. Common inputs include tenant, resource, locale, time range, filter, projection, page and permission scope. A permission change may require a new policy revision or explicit invalidation. Never put an access token into a cache key. If equivalent authorization cannot be established, avoid sharing the cached response.

------------------------------------------------------------------------

# Part 14 --- Canonicalization

## 16. Equivalent Inputs

Canonicalize only when the business contract defines equivalence. Sorting independent filter names can be valid. Sorting a priority list changes its meaning. Preserve case-sensitive IDs, distinguish absent from empty values and specify timezone and precision. Share test vectors across languages so readers and writers generate identical bytes.

------------------------------------------------------------------------

# Part 15 --- Hashed Key Components

## 17. Long Query Parameters

For long filters, bound input size, serialize a versioned canonical representation and use a standard digest such as SHA-256 over the resulting bytes. Keep environment, tenant, service and version explicit. Do not use a runtime's randomized string hash for persistent names. A digest of predictable sensitive data can still expose equality and does not provide confidentiality.

------------------------------------------------------------------------

# Part 16 --- Human-Readable Prefix + Digest

## 18. Operational Pattern

Example:

``` text
search:patient:v3:<digest>
```

This keeps:

``` text
ownership/type visible
```

while bounding variable key length.

------------------------------------------------------------------------

# Part 17 --- TTL Ownership

## 19. Every Ephemeral Pattern Needs Policy

Register the writer, maximum freshness, refresh conditions and whether persistence is allowed. For an expiring string install the value and expiry together with SET EX or PX. Ordinary successful SET replacement clears an existing expiry unless a new expiry or KEEPTTL is supplied. In-place updates such as HSET normally preserve an existing key expiry but create a persistent hash if the key is absent. Check each creation and overwrite path.

------------------------------------------------------------------------

# Part 18 --- Persistent Keys

## 20. Intentional Only

If a pattern is intended to persist:

``` text
TTL = none
```

should be explicit.

Do not treat missing TTL as harmless.

------------------------------------------------------------------------

# Part 19 --- TTL Validation

## 21. Sampling

For a known key, TTL reports seconds and PTTL reports milliseconds. Interpret each observation in context.

| PTTL | Interpretation | Action for this cache |
|---|---|---|
| Positive | Remaining milliseconds | Compare with the registered maximum |
| 0 | No usable millisecond budget | Treat as expiring |
| -1 | Key exists without expiry | Investigate the writer |
| -2 | Key absent at check time | Count separately from persistent keys |

A key can expire between discovery and inspection. A nonpositive EXPIRE duration deletes the key. Avoid using it as a placeholder during remediation.

------------------------------------------------------------------------

# Part 20 --- Namespace Ownership Registry

## 22. Recommended Fields

Maintain:

``` text
key pattern
owning service
team
purpose
data type
TTL
estimated count
estimated size
version
cluster placement requirement
cleanup method
```

This is valuable during incidents and migrations.

------------------------------------------------------------------------

# Part 21 --- Redis Cluster Slotting

## 23. Concept

Redis Open Source Cluster maps key bytes to 16,384 slots using CRC16/XMODEM modulo 16,384. A slot maps to a primary, and the serving node can change during resharding. Equal slots do not imply identical keys. Different slots can reside on the same primary.

For Redis Software check the database hashing policy, proxy configuration and OSS Cluster API setting. Custom hashing rules and the handling of multiple brace pairs can change placement. Treat the offline calculation as an Open Source Cluster reference only.

------------------------------------------------------------------------

# Part 22 --- Hash Tags

## 24. Syntax

Under Redis Open Source Cluster rules, find the first opening brace and the first closing brace after it. Hash the enclosed bytes only when nonempty. Otherwise hash the entire key. Do not search for a better pair.

| Key | Bytes used for hashing |
|---|---|
| `cart:{500-1001}:items` | `500-1001` |
| `cart:{500-1001}:metadata` | `500-1001` |
| `x{}{later}` | Entire key |
| `x{a}{b}` | `a` |
| `x{{a}}` | `{a` |

Prefer one controlled, nonempty tag. Verify actual placement on the target deployment.

------------------------------------------------------------------------

# Part 23 --- Why Co-Locate

## 25. Use Case

In the standard Cluster API, keys participating in a same-slot transaction, multi-key command or script must satisfy that operation's routing constraints. Sharing a physical node today is insufficient. Co-location alone does not make independent commands atomic. Verify exact multi-key support when using Redis Software proxy routing.

------------------------------------------------------------------------

# Part 24 --- Hot-Slot Risk

## 26. Overuse

If every key uses:

``` text
{global}
```

all keys can map to one slot.

This defeats distribution and can create:

``` text
hot shard
CPU skew
network skew
latency
```

------------------------------------------------------------------------

# Part 25 --- Tenant Hash Tag

## 27. Tradeoff

A tag containing only a tenant ID concentrates that tenant's work. When only a cart's fields must be co-located, use a tenant-and-cart tag such as `{500-1001}`. If independent objects need no co-location, leave them untagged. Measure operations, bytes and latency per shard under realistic tenant skew.

------------------------------------------------------------------------

# Part 26 --- Bucketed Hash Tags

## 28. Distribution Option

If grouping is needed, define a stable, versioned mapping from canonical object bytes to a bucket number. Specify the algorithm, encoding, bucket count and cross-language test vectors. For example, `{tenant-500-b03}` groups one bucket. Different tags can still collide in a slot and separate slots may share a shard.

Changing the bucket count can remap existing objects. Treat it as a key migration. Do not split objects that require one atomic operation across buckets.

------------------------------------------------------------------------

# Part 27 --- Keyspace Discovery

## 29. Use `SCAN`

Start SCAN at cursor 0 with a fixed MATCH expression, reuse the returned cursor for that scan target and stop only after processing the page returning 0. An empty page with a nonzero cursor is normal. COUNT suggests work per call. It imposes no hard limit on elements or reply bytes. MATCH may filter after traversal, so even a selective pattern can require a full pass.

Bound time, calls, processing rate and retained results. Mark a stopped traversal incomplete. Preserve the endpoint and cursor context. Never treat the cursor as an offset or progress percentage.

------------------------------------------------------------------------

# Part 28 --- Avoid `KEYS *`

## 30. Production Risk

Do not use broad:

``` redis
KEYS *
```

against large/shared production keyspaces.

`KEYS` can perform expensive synchronous keyspace scanning.

Use `SCAN` for incremental discovery.

------------------------------------------------------------------------

# Part 29 --- `SCAN` Semantics

## 31. Important

A full stable-target iteration returns keys continuously present throughout the pass and may repeat them. Keys created, removed or recreated during the pass have no snapshot guarantee. Processing must tolerate duplicates. Counting observations without deduplication can overcount.

In Open Source Cluster a raw SCAN targets one node. Use supported cluster-aware iteration or maintain a distinct cursor per primary. Confirm coverage for Redis Software proxy endpoints. Reconcile topology changes and failovers before trusting a report. A complete cursor cycle alone cannot certify a global inventory.

------------------------------------------------------------------------

# Part 30 --- Bounded Cleanup

## 32. Pattern

Use discovery only to produce a bounded dry-run inventory. Verify database, environment, tenant, owner, data role, exact key grammar, version and retirement status. Prefer normal expiry for a retired cache.

Between discovery and deletion a writer can replace a key under the same name. A second GET or TTL check followed by deletion still has a race. Quiesce writers or enforce an atomic generation check with the mutation. If ownership cannot be established, leave the key untouched. A prefix match is never sufficient evidence.

------------------------------------------------------------------------

# Part 31 --- `UNLINK`

## 33. Deletion

UNLINK removes names from the keyspace immediately and defers expensive memory reclamation. It offers no ownership check, rollback or immediate RSS guarantee. In standard Cluster mode a multi-key UNLINK must use compatible slots. Use single-key requests or verified same-slot groups within approved request and byte limits. A lost reply leaves an uncertain outcome. Reconcile before further action.

------------------------------------------------------------------------

# Part 32 --- Avoid Flush Commands

## 34. Shared / Production Safety

Never use `FLUSHDB` or `FLUSHALL` to clean up a namespace.

Use precise pattern ownership and bounded deletion.

------------------------------------------------------------------------

# Part 33 --- Cleanup Rate

## 35. Throttle

Set limits for commands per second, keys and bytes per batch, concurrent batches and total work. Begin with a small canary. Stop on an unexpected key, topology change, ownership mismatch, rising tail latency, replication lag or background-free backlog beyond the agreed threshold. Record confirmed, skipped and uncertain counts separately.

------------------------------------------------------------------------

# Part 34 --- Pattern Collision

## 36. Dangerous Prefix

Suppose cleanup intends:

``` text
service:cache:*
```

but another workload also uses that prefix.

Cleanup can delete unrelated data.

Namespace ownership must be unambiguous.

------------------------------------------------------------------------

# Part 35 --- Environment Collision

## 37. Example

If staging and production accidentally use the same Redis database and
identical keys:

``` text
service:cache:123
```

one environment can overwrite another.

Prefer infrastructure isolation. For shared deployments, define explicit namespaces and access controls.

------------------------------------------------------------------------

# Part 36 --- Tenant Collision

## 38. Missing Tenant ID

Bad:

``` text
profile:user:1001
```

if user IDs are only unique within a tenant.

Better:

``` text
profile:tenant:500:user:1001
```

Correct identity dimensions belong in the key.

------------------------------------------------------------------------

# Part 37 --- Key Type Ownership

## 39. Stable Type

A pattern should have an expected Redis type:

``` text
string
hash
set
sorted set
list
stream
```

Changing a key from string to hash without versioning can create
`WRONGTYPE` failures during mixed deployments.

------------------------------------------------------------------------

# Part 38 --- Type Migration

## 40. Safer Pattern

Move to a distinct versioned namespace. Deploy compatible readers first, coordinate invalidation for both versions, cap fallback traffic and monitor mismatches. Retire the old writers, confirm rollback coverage and let old entries expire. Reuse the schema and revision checks from [Chapter 28](28-redis-serialization-compression-value-size-engineering.md).

------------------------------------------------------------------------

# Part 39 --- Keyspace Notifications

## 41. Not a Generic Inventory System

Keyspace notifications depend on enabled event classes and Pub/Sub delivery. A disconnected subscriber misses events. An expiry notification occurs when Redis removes the expired key, which may be later than its nominal deadline. Validate node coverage and reconcile against authoritative records. Avoid using notification counts as an inventory or deletion ledger.

------------------------------------------------------------------------

# Part 40 --- Key Count

## 42. Observe Growth

Track:

``` text
total keys
keys by major namespace where feasible
expiring vs. persistent
creation rate
expiration rate
deletion rate
```

Avoid metrics with one label per raw key.

------------------------------------------------------------------------

# Part 41 --- Cardinality

## 43. Estimate Before Launch

For a key pattern:

``` text
tenants
×
users/tenant
×
objects/user
×
versions
```

Estimate peak cardinality.

------------------------------------------------------------------------

# Part 42 --- Keyspace and Memory

## 44. Capacity

Total memory includes:

``` text
keys
values
Redis object metadata
allocator overhead
data-structure overhead
```

Short values with very long keys can make key overhead significant.

------------------------------------------------------------------------

# Part 43 --- Keyspace and Backups

## 45. Operational Impact

More keys and more bytes affect:

``` text
persistence
backup
replication
recovery
migration
```

Keyspace design is also recovery design.

------------------------------------------------------------------------

# Part 44 --- Observability

## 46. Recommended Metrics

Track where practical:

``` text
key_count
key_creation_rate
expired_keys_rate
evicted_keys_rate
persistent_key_fraction
key_size_distribution
value_size_distribution
namespace_growth
```

------------------------------------------------------------------------

## 47. Cluster Distribution

Track:

``` text
keys/shard
memory/shard
ops/sec/shard
CPU/shard
network/shard
```

A balanced key count does not guarantee balanced traffic.

------------------------------------------------------------------------

# Part 45 --- Hands-On Lab

## 48. Objectives

The default lab builds six names, computes reference slots, audits simulated SCAN pages and tests migration eligibility. The optional live exercise measures six expiring strings in an isolated database. Its cleanup method is automatic expiry. Destructive remediation remains a runbook exercise.

------------------------------------------------------------------------

## 49. Prerequisites

Use Python 3 with assertions enabled. The offline scripts require only the standard library. For optional live work use [Chapter 11's connection helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Verify trusted CA and hostname, binary replies, scoped credentials, finite timeouts and no automatic retries.

Choose a tiny, exclusive disposable database with confirmed single-endpoint SCAN coverage. Permit connection setup, PING, SET, SCAN, PTTL and MEMORY USAGE as supported. Scope key operations to the synthetic namespace. SCAN can expose unrelated names, so do not run this exercise on a shared database. No deletion privileges are needed.

------------------------------------------------------------------------

# Part 46 --- Create Lab Keys

## 50. Examples

Compare the simulated lab and test environment names in §58. Both are synthetic strings in one disposable lab. Never point the example at real production or staging endpoints.

------------------------------------------------------------------------

# Part 47 --- Tenant Keys

## 51. Examples

Compare cart 1001 in tenants 500 and 600. The two byte strings must differ. Then try a wildcard or a brace pair as the tenant. Construction must fail before any Redis command. These checks test naming, while real authorization tests remain separate.

------------------------------------------------------------------------

# Part 48 --- Key Length Lab

## 52. Compare

The final two fixture suffixes are 3 and 28 bytes. They share the same run prefix, one-byte value and lifetime. Compare their allocation samples, allowing for allocator rounding. This pair illustrates measurement technique and cannot establish fleet-wide savings.

------------------------------------------------------------------------

# Part 49 --- TTL Audit

## 53. Commands

Use the fake client in §59 to inject persistent, missing, expiring and overlong TTLs without creating persistent Redis data. The optional live lab accepts only positive PTTL observations at or below 60,000 ms.

------------------------------------------------------------------------

# Part 50 --- Version Migration Lab

## 54. v1 and v2

The two cart versions in §58 carry a one-byte measurement fixture. They test name separation only. Use §60 to test a real field transformation and freshness decisions offline.

------------------------------------------------------------------------

# Part 51 --- Hash-Tag Lab

## 55. Keys

Compare the two cart tags in §58. Both should map to slot 11698 under the Open Source algorithm. Where supported, compare with CLUSTER KEYSLOT for each exact synthetic name on the approved deployment. Document custom hashing or API limitations before interpreting differences.

------------------------------------------------------------------------

# Part 52 --- Hot-Tag Lab

## 56. Demonstration

Generate 100 distinct names with the same global tag in memory. Count distinct reference slots. Expect one. This proves placement concentration under the reference algorithm. It does not measure shard load.

------------------------------------------------------------------------

# Part 53 --- Safe `SCAN` Lab

## 57. Discovery limits

The live example restricts the pattern to a generated hexadecimal run ID. It stops after 20 pages, more than 64 observed names, unexpected keys or a ten-second soft deadline. It sleeps briefly between pages. These checks bound processing after replies arrive. They cannot constrain an individual response or interrupt an in-progress socket call.

------------------------------------------------------------------------

# Part 54 --- Python Discovery Lab

## 58. Create `chapter29_keyspace_lab.py`

Save this file and run `python chapter29_keyspace_lab.py` offline. Expect six distinct names, lengths [34, 35, 34, 34, 3, 28], equal cart slots and one global slot.

```python
from binascii import crc_hqx
from secrets import token_hex
from re import fullmatch
from time import monotonic, sleep


def cart(env, tenant, version, item):
    if env not in ("lab", "test") or version not in ("v1", "v2"):
        raise ValueError("unsupported scope")
    for number in (tenant, item):
        if type(number) is not int or not 1 <= number <= 999999:
            raise ValueError("invalid ID")
    return f"{env}:orders:tenant:{tenant}:cart:{version}:{item}".encode("ascii")


def slot(key):
    start = key.find(b"{")
    stop = key.find(b"}", start + 1)
    part = key[start + 1:stop] if start >= 0 and stop > start + 1 else key
    return crc_hqx(part, 0) % 16384


def fixtures(prefix):
    return [prefix + cart(*args) for args in (
        ("lab", 500, "v1", 1001), ("test", 500, "v1", 1001),
        ("lab", 600, "v1", 1001), ("lab", 500, "v2", 1001)
    )] + [prefix + b"k:1", prefix + b"catalog:product:summary:v1:1"]


def audit(client, prefix, deadline, clock=monotonic, pause=sleep):
    if type(prefix) is not bytes or not fullmatch(rb"tutorial:chapter29:[0-9a-f]{32}:", prefix):
        raise ValueError("invalid run prefix")
    allowed = set(fixtures(prefix))
    seen = set()
    cursor = observations = 0
    for page in range(1, 21):
        if clock() >= deadline:
            raise TimeoutError("incomplete scan")
        cursor, keys = client.scan(cursor=cursor, match=prefix + b"*", count=8)
        observations += len(keys)
        if observations > 64 or not allowed.issuperset(keys):
            raise RuntimeError("unexpected scan scope or size")
        seen.update(keys)
        if cursor == 0:
            break
        pause(0.05)
    else:
        raise RuntimeError("page cap reached")
    if seen != allowed:
        raise RuntimeError("incomplete fixture coverage")
    rows = []
    for key in sorted(seen):
        if clock() >= deadline:
            raise TimeoutError("incomplete audit")
        ttl = client.pttl(key)
        if not 0 < ttl <= 60000:
            raise RuntimeError("missing, persistent or unexpected TTL")
        if clock() >= deadline:
            raise TimeoutError("incomplete audit")
        memory = client.memory_usage(key)
        if type(memory) is not int or memory <= 0:
            raise RuntimeError("missing allocation")
        rows.append((len(key), ttl, memory))
    if clock() >= deadline:
        raise TimeoutError("late audit")
    return page, observations, rows


def run(client):
    prefix = b"tutorial:chapter29:" + token_hex(16).encode() + b":"
    print("Synthetic run prefix", prefix.decode())
    deadline = monotonic() + 10
    for key in fixtures(prefix):
        if monotonic() >= deadline:
            raise TimeoutError("creation budget exhausted")
        if client.set(key, b"x", nx=True, ex=60) is not True:
            raise RuntimeError("creation unconfirmed")
    pages, observations, rows = audit(client, prefix, deadline)
    print("Pages, observations, unique fixtures", pages, observations, len(rows))
    print("Key bytes, PTTL ms, allocation bytes", rows)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--live"]:
        from ttl_connection import connect_approved
        client = connect_approved("DISPOSABLE KEYSPACE LAB")
        try:
            run(client)
        except Exception as exc:
            raise SystemExit(f"Inconclusive: {type(exc).__name__}. Allow expiry.") from None
        finally:
            client.close()
    elif len(sys.argv) == 1:
        print("Distinct names", len(set(fixtures(b""))))
        print("Key lengths", [len(k) for k in fixtures(b"")])
        print("Cart slots", [slot(b"cart:{500-1001}:" + field)
                              for field in (b"items", b"metadata")])
        print("Global slots", len({slot(b"{global}:" + str(i).encode())
                                  for i in range(100)}))
    else:
        raise SystemExit("Use no arguments or --live")
```

Only after §49 run `python chapter29_keyspace_lab.py --live`. Record the synthetic run prefix. Expect six unique keys with positive TTLs. Raw observations can exceed six. A collision or timeout stops the run without replay.

------------------------------------------------------------------------

# Part 55 --- Offline Discovery Checks

## 59. Cursor and TTL checks

Save as `check29.py` and run `python check29.py`. The first page is empty, the second and third overlap, and the last contains keys even though its cursor is zero. Expect three pages, seven observations and six unique keys. The fake allocation is a placeholder.

```python
from chapter29_keyspace_lab import audit, cart, fixtures, slot
from binascii import crc_hqx

prefix = b"tutorial:chapter29:" + b"a" * 32 + b":"
keys = fixtures(prefix)


class Fake:
    ttl = 20000

    def scan(self, cursor, match, count):
        assert match == prefix + b"*" and count == 8
        return {0: (7, []), 7: (4, keys[:3]), 4: (0, keys[2:])}[cursor]

    def pttl(self, key):
        return self.ttl

    def memory_usage(self, key):
        return 128


def check(client):
    return audit(client, prefix, 10, clock=lambda: 0, pause=lambda _: None)


assert len(set(keys)) == 6
assert slot(b"123456789") == 12739
assert slot(b"x{}{a}") == crc_hqx(b"x{}{a}", 0) % 16384
assert slot(b"x{a}{b}") == slot(b"a")
assert slot(b"x{{a}}") == slot(b"{a")
assert slot(b"x{a") == crc_hqx(b"x{a", 0) % 16384
for bad in (True, 0, -1, 1000000, "1:2", "*", "{global}"):
    try:
        cart("lab", bad, "v1", 1)
    except ValueError:
        continue
    raise AssertionError("invalid tenant accepted")
client = Fake()
pages, observations, rows = check(client)
assert (pages, observations, len(rows)) == (3, 7, 6)
for client.ttl in (-2, -1, 0, 60001):
    try:
        check(client)
    except RuntimeError:
        continue
    raise AssertionError("invalid TTL accepted")
print("Key, slot, scan and TTL checks passed")
```

------------------------------------------------------------------------

# Part 56 --- Migration Script Concept

## 60. v1 to v2

Save as `migration29.py` and run `python migration29.py`. The pure function maps v1 quantity to v2 units and caps the candidate lifetime at five seconds. The elapsed time includes work since a trusted snapshot. The function issues no Redis writes.

```python
def candidate(old, current_revision, deleted, elapsed_ms):
    # A trusted snapshot supplies revision, remaining TTL and v1 quantity.
    revision, ttl_ms, qty = old
    if any(type(x) is not int for x in
           (revision, current_revision, ttl_ms, qty, elapsed_ms)):
        raise ValueError("invalid field")
    if elapsed_ms < 0 or revision < 1 or not 0 <= qty <= 100:
        raise ValueError("invalid input")
    if deleted is not False or revision != current_revision or ttl_ms <= elapsed_ms:
        return None
    return {"schema": 2, "units": qty, "revision": revision}, min(5000, ttl_ms - elapsed_ms)


if __name__ == "__main__":
    old = (41, 4000, 3)
    assert candidate(old, 41, False, 600) == ({"schema": 2, "units": 3, "revision": 41}, 3400)
    assert candidate(old, 42, False, 600) is None
    assert candidate(old, 41, True, 600) is None
    assert candidate(old, 41, False, 4000) is None
    assert candidate((41, -1, 3), 41, False, 0) is None
    print("Five migration checks passed")
```

A successful candidate is still subject to a race. Revalidate source revision, deletion status and remaining freshness atomically with publication at the authority, accounting for any additional delay. Without that guarantee, skip write-back. SET NX alone cannot detect a deletion or a delayed stale writer.

------------------------------------------------------------------------

# Part 57 --- Failure Injection

## 61. Failure 1 --- Missing Environment Namespace

Create identical keys from two simulated environments.

Observe overwrite/collision risk.

------------------------------------------------------------------------

## 62. Failure 2 --- Missing Tenant Identity

Use the same object ID for two tenants without tenant identity in the
key.

Observe data collision.

------------------------------------------------------------------------

## 63. Failure 3 --- Missing TTL

Use the simulated -1 result in §59. Require a failed audit, identify the writer and correct initialization. Do not create persistent keys for this test.

------------------------------------------------------------------------

## 64. Failure 4 --- Wrong Type During Migration

Model a v1 string and a hash reader using the same key. Expect HGET to fail with WRONGTYPE. A SET can also replace an existing hash outright. Separate versions before rollout.

------------------------------------------------------------------------

## 65. Failure 5 --- Overly Long Keys

Use the 25-byte difference from §52 and multiply by expected cardinality. Compare this estimate with measured allocations from a small sample. Do not generate a large live keyspace.

------------------------------------------------------------------------

## 66. Failure 6 --- Ambiguous Cleanup Prefix

Compare the synthetic names `cache-a:1` and `cache-admin:1`. The glob `cache-a*` matches both. The delimiter in `cache-a:*` excludes the second. Test the complete grammar and ownership separately. Never delete from this demonstration.

------------------------------------------------------------------------

## 67. Failure 7 --- Hot Hash Tag

Use the in-memory global tag example from §56. Compare key count with distinct slots and explain why average cluster CPU can hide an overloaded shard.

------------------------------------------------------------------------

## 68. Failure 8 --- Migration Doubles Keyspace

Model 100,000 objects with both versions resident. The count reaches 200,000, but memory depends on each representation. Calculate overlap from both mean allocations and set a retirement deadline.

------------------------------------------------------------------------

## 69. Failure 9 --- `SCAN` During Mutation

Use §59 to reproduce duplicate observations. Change the fake PTTL to -2 to model disappearance after discovery. The lab must report incomplete evidence.

------------------------------------------------------------------------

## 70. Failure 10 --- Cleanup Too Fast

Model 10,000 eligible items at 100 items/s. The ideal lower bound is 100 seconds before pauses and verification. Simulate a latency stop after 20 seconds and report at most 2,000 attempted items, with confirmed outcomes tracked separately.

------------------------------------------------------------------------

# Part 58 --- Troubleshooting

## 71. Key Count Growing

Check:

``` text
namespace
creation rate
TTL coverage
expiration rate
new application release
migration versions
```

------------------------------------------------------------------------

## 72. Memory Growing but Value Sizes Stable

Check:

``` text
key count
key length
duplicate versions
persistent keys
data-structure overhead
```

------------------------------------------------------------------------

## 73. `WRONGTYPE` Errors

Check:

``` text
key naming collision
mixed application versions
in-place data-type migration
manual writes
```

------------------------------------------------------------------------

## 74. Cross-Slot Error

Check:

``` text
keys involved
hash tags
slot placement
client operation
```

Do not add a universal hash tag as a quick workaround.

------------------------------------------------------------------------

## 75. One Shard Hot

Check:

``` text
hot keys
hash tags
tenant concentration
ops/sec/shard
network/shard
CPU/shard
```

Balanced memory does not guarantee balanced traffic.

------------------------------------------------------------------------

## 76. Unexpected Persistent Keys

Audit:

``` text
TTL
writer code
failed initialization path
migration path
manual operations
```

------------------------------------------------------------------------

## 77. Cleanup Deleted Wrong Keys

Immediately:

``` text
stop cleanup job
identify exact pattern
assess authoritative source/recovery
preserve evidence
```

Do not continue destructive automation while investigating.

------------------------------------------------------------------------

## 78. Old Version Never Disappears

Check:

``` text
old writers still active
fallback repopulates old keys
TTL too long
persistent old keys
migration incomplete
```

------------------------------------------------------------------------

# Part 59 --- Production Runbooks

## 79. Runbook --- Unexpected Keyspace Growth

``` text
1. Measure total key growth.
2. Identify growing namespace.
3. Identify owning service.
4. Check TTL coverage.
5. Check release/migration changes.
6. Estimate memory runway.
7. Stop runaway creation if needed.
8. Correct TTL/key lifecycle.
9. Clean only confirmed keys in bounded batches.
10. Verify growth stops.
```

------------------------------------------------------------------------

## 80. Runbook --- Hot Slot / Shard

``` text
1. Identify hot shard.
2. Identify hot keys/patterns.
3. Inspect hash tags.
4. Identify tenant/resource skew.
5. Confirm atomic co-location requirements.
6. Remove unnecessary co-location in new version.
7. Migrate gradually.
8. Load-test distribution.
9. Monitor per-shard CPU/network/P99.
10. Document placement rules.
```

------------------------------------------------------------------------

## 81. Runbook --- Wrong Key Cleanup

``` text
1. Stop cleanup immediately.
2. Preserve command/job details.
3. Identify deleted namespace.
4. Determine Redis role: cache or authoritative.
5. Rebuild derived cache from source if safe.
6. Restore authoritative data using approved recovery if required.
7. Disable ambiguous cleanup pattern.
8. Add dry-run inventory.
9. Add bounded deletion safeguards.
10. Review ownership convention.
```

------------------------------------------------------------------------

## 82. Runbook --- Key Version Migration

``` text
1. Define v1/v2 patterns.
2. Deploy readers compatible with both.
3. Begin v2 writes.
4. Measure fallback.
5. Bound migration traffic.
6. Verify v2 correctness.
7. Stop v1 writers.
8. Allow v1 TTL retirement or controlled cleanup.
9. Verify v1 count reaches target.
10. Remove fallback after validation.
```

------------------------------------------------------------------------

## 83. Runbook --- Missing TTL

``` text
1. Identify affected key pattern.
2. Confirm intended lifecycle.
3. Measure persistent-key count.
4. Identify writer path.
5. Fix TTL creation atomically where needed.
6. Decide safe TTL for existing keys.
7. Apply remediation in bounded batches.
8. Monitor expiration/load.
9. Confirm new keys have TTL.
10. Add TTL audit alert/report.
```

------------------------------------------------------------------------

# Part 60 --- Keyspace Design Template

## 84. Fields

``` text
Service:
Environment:
Domain/object:
Key pattern:
Example key:
Owner/team:
Redis data type:
Identifier fields:
Tenant field:
Version:
TTL:
TTL refresh:
Persistent allowed:
Expected key count:
Average key bytes:
Average value bytes:
Hash tag:
Co-location requirement:
Expected ops/sec:
Hot-key risk:
Hot-slot risk:
Migration strategy:
Discovery pattern:
Cleanup method:
Metrics:
```

------------------------------------------------------------------------

# Part 61 --- Namespace Registry Example

## 85. Table

| Pattern | Owner | Type | Lifetime | Expected keys | Retirement |
|---|---|---|---|---:|---|
| `lab:orders:tenant:<id>:cart:v1:<id>` | Orders | String | 1 h | 500,000 | Expire after writer retirement |
| `lab:identity:tenant:<id>:session:v2:<id>` | Identity | Hash | 30 min | 2,000,000 | Session revocation policy |
| `lab:catalog:tenant:<id>:product:v3:<id>` | Catalog | String | 6 h | 1,000,000 | Invalidate on change and expire |

These are illustrative registry entries. Angle brackets describe fields, not executable glob patterns. The optional lab overrides lifetimes to 60 seconds for synthetic strings only.

------------------------------------------------------------------------

# Part 62 --- Cleanup Safety Checklist

## 86. Before Deletion

- [ ] Confirm database identity, environment, tenant and namespace owner.
- [ ] Establish whether data is authoritative, derived or active coordination state.
- [ ] Record the approved scope, expected count range, TTLs and type.
- [ ] Complete a read-only dry run with documented cursor and topology coverage.
- [ ] Confirm writer retirement or atomic protection against replacement.
- [ ] Verify recovery, rate limits, stop conditions and monitoring.
- [ ] Reconcile each uncertain outcome before continuing.
- [ ] Verify retained neighbors and record the final inventory.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 87. Keyspace Engineering

-   [ ] Naming convention documented.
-   [ ] Service ownership visible.
-   [ ] Environment strategy documented.
-   [ ] Tenant identity included where required.
-   [ ] Sensitive data excluded from keys.
-   [ ] Variable inputs canonicalized.
-   [ ] Long variable inputs hashed where appropriate.
-   [ ] Key-length tradeoff measured.
-   [ ] Key versioning strategy defined.
-   [ ] Redis data type per pattern documented.
-   [ ] TTL ownership documented.
-   [ ] Persistent-key policy documented.
-   [ ] TTL audit tested.
-   [ ] Expected cardinality calculated.
-   [ ] Memory impact estimated.
-   [ ] Hash-tag use documented.
-   [ ] Co-location requirements validated.
-   [ ] Hot-slot risk tested.
-   [ ] `SCAN` used for discovery.
-   [ ] `KEYS *` avoided operationally.
-   [ ] Bounded cleanup implemented.
-   [ ] `FLUSHDB`/`FLUSHALL` excluded from application cleanup.
-   [ ] Migration tested.
-   [ ] Old-version retirement defined.
-   [ ] Namespace observability available.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 88. Questions

You should be able to answer:

1.  Why are Redis key names part of the data model?
2.  What should a naming convention communicate?
3.  Why can environment prefixes help?
4.  Why are prefixes not a security boundary?
5.  Why include service ownership?
6.  Why include tenant identity when IDs are tenant-local?
7.  Why avoid sensitive data in keys?
8.  What is the tradeoff of long key names?
9.  Why can over-abbreviation hurt operations?
10. Why version keys?
11. Why must cache keys include all result-affecting inputs?
12. What is canonicalization?
13. Why hash large query inputs?
14. What is TTL ownership?
15. What does TTL `-1` mean?
16. Why maintain a namespace registry?
17. What is a Redis Cluster hash slot?
18. What does a hash tag do?
19. Why can hash-tag overuse create hot slots?
20. Why might tenant-level co-location be risky?
21. Why use `SCAN` instead of broad `KEYS` in production?
22. Is `SCAN` a transactional snapshot?
23. Why use bounded cleanup?
24. What does `UNLINK` provide?
25. Why avoid `FLUSHDB`/`FLUSHALL` for application cleanup?
26. Why can in-place type migration cause `WRONGTYPE`?
27. Why monitor persistent-key fraction?
28. Why can balanced key counts still produce shard imbalance?
29. Why can migrations temporarily increase key count/memory?
30. What must pass before a keyspace design is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 89. Lab Completion

-   [ ] Created environment-aware keys.
-   [ ] Created service/domain namespaces.
-   [ ] Created tenant-aware keys.
-   [ ] Compared key lengths.
-   [ ] Measured `MEMORY USAGE`.
-   [ ] Audited TTLs.
-   [ ] Simulated a missing TTL.
-   [ ] Created v1/v2 keys.
-   [ ] Tested hash-tag examples.
-   [ ] Reviewed slot placement where supported.
-   [ ] Demonstrated hot-tag risk.
-   [ ] Used `SCAN`.
-   [ ] Ran the bounded Python discovery example.
-   [ ] Created TTL audit.
-   [ ] Verified expiry of the six synthetic fixtures.
-   [ ] Reviewed migration logic.
-   [ ] Tested missing environment identity.
-   [ ] Tested missing tenant identity.
-   [ ] Tested missing TTL.
-   [ ] Tested `WRONGTYPE`.
-   [ ] Tested ambiguous cleanup prefix.
-   [ ] Tested migration keyspace growth.
-   [ ] Reviewed `SCAN` under mutation.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed keyspace design template.
-   [ ] Completed cleanup safety checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 90. Lab Cleanup

The offline scripts create no keys. The optional live run uses six SET NX EX operations and closes the client. Allow 60 seconds after the last possible write plus a margin for expiry. Using the recorded prefix and fixtures(), check PTTL on only the six known names through the approved connection. Expect -2 for each. If a collision occurred, an existing name may belong to another run. Never remove it.

If a key persists, a write outcome is unknown or the connection failed, stop and reconcile with the disposable database owner. No prefix deletion or database flush is required.

------------------------------------------------------------------------

# 91. Key Takeaways

1.  Redis key names are part of application architecture and operations.
2.  Namespaces should make ownership and purpose understandable.
3.  Environment prefixes help avoid collisions but are not security
    isolation.
4.  Tenant identity must be included when required for uniqueness and
    ownership.
5.  Sensitive information should not be exposed unnecessarily in key
    names.
6.  Key length affects memory at large cardinality, but readability has
    operational value.
7.  Versioned keys make schema/type migrations safer.
8.  Cache keys must represent every input that affects the cached
    result.
9.  Canonicalization prevents duplicate cache entries for equivalent
    requests.
10. TTL ownership should be explicit for every ephemeral namespace.
11. Persistent cache keys should be intentional, not accidental.
12. Hash tags are placement tools, not decorative naming syntax.
13. Overusing one hash tag can create a hot slot and shard.
14. Tenant-level co-location should be reviewed for large or hot
    tenants.
15. Use `SCAN` for incremental production discovery.
16. `SCAN` is not a transactional keyspace snapshot.
17. Use bounded `UNLINK` cleanup for owned namespaces where appropriate.
18. Never use broad flush commands as normal application cleanup.
19. Track key count, TTL coverage, namespace growth, and per-shard
    distribution.
20. Production keyspace design must include naming, ownership,
    lifecycle, placement, migration, discovery, cleanup, and recovery.

------------------------------------------------------------------------

# 92. References

- [SCAN cursor and iteration semantics](https://redis.io/docs/latest/commands/scan/)
- [KEYS and glob patterns](https://redis.io/docs/latest/commands/keys/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [SET expiry behavior](https://redis.io/docs/latest/commands/set/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [CLUSTER KEYSLOT](https://redis.io/docs/latest/commands/cluster-keyslot/)
- [Keyspace notifications](https://redis.io/docs/latest/develop/pubsub/keyspace-notifications/)
- [Redis ACLs](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
- [Redis keys and values](https://redis.io/docs/latest/develop/using-commands/keyspace/)
- [Redis Software clustering and hashing policies](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Redis Software OSS Cluster API](https://redis.io/docs/latest/operate/rs/clusters/optimize/oss-cluster-api/)
- [Python CRC calculation](https://docs.python.org/3/library/binascii.html)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)

Continue to [Chapter 30 — Redis Multi-Tenancy, Isolation & Noisy-Neighbor Engineering](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 30 — Redis Multi-Tenancy, Isolation & Noisy-Neighbor Engineering](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md)

Chapter 30 will cover:

-   tenant isolation models
-   shared vs. dedicated databases
-   namespace isolation
-   security boundaries
-   per-tenant quotas
-   rate limiting
-   memory fairness
-   hot tenants
-   noisy-neighbor detection
-   shard skew
-   tenant-aware observability
-   tenant migrations
-   blast-radius reduction
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
