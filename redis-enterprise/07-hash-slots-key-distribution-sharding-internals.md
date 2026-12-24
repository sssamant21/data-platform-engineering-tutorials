# Chapter 07 — Hash Slots, Key Distribution & Sharding Internals

[← Previous · 06](06-redis-enterprise-nodes-shards-proxies-placement.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 08 →](08-replication-architecture-primary-replica-behavior.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Engineering\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers,
Developers\
**Lab type:** Key-distribution analysis, hash-tag experiments, skew
simulation, multi-key design review, resharding planning,
troubleshooting, and production acceptance\
**Review scope:** Redis Software (self-managed), standard and OSS Cluster API routing; official documentation reviewed 2026-12-22. Verify the installed release and configuration before any live exercise. All failure scenarios are tabletop.

------------------------------------------------------------------------

## 1. Objective

Sharding is how a Redis database distributes keys and workload across
multiple primary shards.

From an application perspective, the database still appears as one
logical Redis service:

``` text
Application
    |
    v
Database Endpoint
    |
    v
Routing Layer
    |
    +----> Primary Shard 1
    +----> Primary Shard 2
    +----> Primary Shard 3
    +----> Primary Shard 4
```

But key names and workload patterns influence how traffic reaches those
shards.

This chapter teaches the operational model behind key distribution so
that application teams and SREs can recognize:

``` text
healthy distribution
hot keys
hot partitions
intentional co-location
accidental co-location
multi-key constraints
shard imbalance
resharding requirements
```

By the end, you should be able to:

-   Explain why Redis Enterprise shards databases.
-   Explain deterministic key distribution.
-   Understand Redis hash-slot concepts.
-   Explain CRC16-based slot selection in Redis Cluster-compatible
    hashing.
-   Explain hash tags using `{...}`.
-   Understand why hash tags intentionally co-locate related keys.
-   Recognize hash-tag abuse.
-   Distinguish a hot key from a hot partition.
-   Distinguish key-count balance from workload balance.
-   Review multi-key operations for sharded deployments.
-   Analyze key-distribution problems.
-   Understand why more shards do not fix every hotspot.
-   Understand resharding at an operational level.
-   Build a shard-distribution baseline.
-   Troubleshoot shard skew safely.

------------------------------------------------------------------------

# Part 1 --- Why Sharding Exists

## 2. Single-Shard Database

Conceptually:

``` text
Database
    |
    v
Primary Shard 1
```

All keys and commands for that database are handled by one primary
shard.

This can be appropriate for smaller workloads.

However, one shard has finite:

``` text
CPU
memory
command-processing capacity
network capacity
```

In standard Redis Software proxy mode the database endpoint fronts the shard rather than exposing a physical shard address. Replica copies are not additional primary partitions. This discussion assumes a normal single-region database, not an Active-Active deployment.

------------------------------------------------------------------------

## 3. Multi-Shard Database

A larger database can use multiple primary shards:

``` text
Database
|
+-- Primary Shard 1
+-- Primary Shard 2
+-- Primary Shard 3
+-- Primary Shard 4
```

The objective is to distribute:

``` text
keys
memory
requests
CPU work
```

across multiple shard processes.

The workload is distributed only to the extent that the keys and operations actually spread across primary partitions. Proxies, network links and physical nodes can also be bottlenecks. Adding physical nodes does not necessarily increase the configured database primary-shard count (see [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md)).

------------------------------------------------------------------------

## 4. Sharding Is Not Replication

Sharding:

``` text
splits the dataset
```

Replication:

``` text
creates redundant copies
```

Example:

``` text
P1 -> R1
P2 -> R2
P3 -> R3
P4 -> R4
```

There are four primary partitions plus four replica copies.

Do not confuse:

``` text
more shards
```

with:

``` text
more replicas
```

They solve different problems.

Replicas provide redundancy and participate in failover where configured and healthy; replication is asynchronous in ordinary primary/replica architecture. A replica is not an independent partition or an automatically available read-scaling tier. Review the deployment-specific read consistency model before designing replica reads.

------------------------------------------------------------------------

# Part 2 --- Deterministic Key Placement

## 5. Why Placement Must Be Deterministic

A routing function maps the exact key bytes to a logical slot; a slot ownership map determines the responsible primary.

``` text
key bytes -> hash input -> hash slot -> current owning primary
```

Under an unchanged hashing policy, a key's slot does not change when the database is resharded. The *owner* of the slot can change. A same-slot group is routed to the same primary in stable topology; different slots can also have the same primary owner. A hash collision does not mean Redis treats different keys as identical: key identity still uses the full key bytes.

------------------------------------------------------------------------

# Part 3 --- Redis Hash Slots

## 6. Redis Cluster-Compatible Slot Model

For the Redis OSS Cluster specification, the logical space consists of 16,384 slots (0–16,383). Compute CRC16-XMODEM over the key bytes, or the valid tag bytes described below, then take the remainder modulo 16,384.

- Polynomial: 0x1021; initial CRC: 0; no input/output reflection; final XOR: 0.
- Reference check: ASCII `123456789` gives CRC `0x31C3`.
- Slot identifiers are not shard IDs and more shards do not imply more slots.

**Redis Software distinction:** standard 16K hashing is compatible for ordinary untagged keys and single non-empty hash tags. Redis Software also supports legacy 4K slot policies (1–4096) and custom PCRE tag extraction rules. Multiple-brace behavior can differ from OSS Cluster. Inspect the database's hashing policy, slot ranges and API mode rather than assuming this formula applies to every database. The Python lab implements the OSS specification, not the proprietary custom/legacy algorithms.

See [Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/), [Redis Software clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/) and [database object fields](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/).

------------------------------------------------------------------------

## 7. Logical Example

Using the OSS CRC16-XMODEM calculation for these ASCII keys:

| Key | Calculated slot | Owner in the illustrative map |
| --- | ---: | --- |
| `user:1001` | 5712 | P2 |
| `user:1002` | 9779 | P3 |
| `user:1003` | 13842 | P4 |

Suppose P1 owns slots 0–4095, P2 owns 4096–8191, P3 owns 8192–12287 and P4 owns 12288–16383. These are deliberately simplified equal, contiguous ranges, not observed Redis Software placement. The real platform-managed map must be inspected. Different keys can collide at one slot, and equal slot ranges do not imply equal key count or equal load.

------------------------------------------------------------------------

# Part 4 --- Hash Tags

## 8. Hash Tag Syntax

In Redis OSS Cluster, hash the bytes between the first opening brace and the first subsequent closing brace only when that substring is non-empty; otherwise hash the entire key.

| Key (ASCII example) | Bytes hashed by OSS Cluster |
| --- | --- |
| `profile:{customer:1001}` | `customer:1001` |
| `cart:{customer:1001}` | `customer:1001` |
| `foo{}{bar}` | whole key |
| `foo{bar` | whole key |
| `foo{bar}{baz}` | `bar` |
| `foo{{bar}}zap` | `{bar` |

For portable standard Redis Software/OSS Cluster key naming, use exactly one well-formed non-empty tag or no braces at all. Redis Software can choose different tags for keys with multiple brace groups, and custom hashing follows its configured rules, not the table. Verify exact behavior with the deployed configuration before relying on edge cases. Never use arbitrary unescaped user input as a tag.

------------------------------------------------------------------------

## 9. Why Hash Tags Exist

Hash tags can intentionally co-locate related keys.

Without tags:

``` text
profile:1001
cart:1001
session:1001
```

may map to different slots.

With:

``` text
profile:{1001}
cart:{1001}
session:{1001}
```

they share the same hash tag:

``` text
1001
```

and therefore the same logical slot.

Different tag values do not guarantee different slots; there are only 16,384 slots in the standard 16K model. Co-location is guaranteed by the same effective hash input under the same policy, not by assuming each tag has a unique shard.

------------------------------------------------------------------------

## 10. Multi-Key Motivation

Some multi-key operations require or benefit from keys being in the same
slot depending on deployment mode, client, proxy behavior, and command.

Hash tags give the application a way to control co-location
deliberately.

However:

> Hash tags are a data-modeling tool, not a default naming convention.

Use hash tags for operations that actually require same-slot locality, for example a multi-key transaction or script supported by the deployed database. Co-location alone does not make a sequence of separate commands atomic. Cross-slot proxy support for a command is not a guarantee of globally atomic execution.

------------------------------------------------------------------------

# Part 5 --- Hash-Tag Risk

## 11. Accidental Concentration

Bad pattern:

``` text
user:{all}:1
user:{all}:2
user:{all}:3
user:{all}:4
...
```

Every key uses:

``` text
{all}
```

Therefore every key hashes to the same slot.

A database with many shards can still concentrate this workload into one
partition.

------------------------------------------------------------------------

## 12. Better Distribution

For customer-local co-location:

``` text
profile:{customer:1001}
cart:{customer:1001}

profile:{customer:1002}
cart:{customer:1002}

profile:{customer:1003}
cart:{customer:1003}
```

Each customer can map independently while related keys for the same
customer remain co-located.

This can provide:

``` text
locality within customer
+
distribution across customers
```

For a large tenant, consider a stable per-object or tenant-plus-bucket tag only if the application can accept partition-local atomicity, bounded fan-out and additional aggregation. Define the bucket function, encoding and bucket count as a versioned application contract; changing it changes key placement/names and requires a migration plan. Do not use PHI, secrets or direct customer identifiers in examples or operational logs.

------------------------------------------------------------------------

# Part 6 --- Hot Keys

## 13. What Is a Hot Key?

A hot key receives disproportionate traffic.

Example:

``` text
configuration:global
```

receives:

``` text
200,000 GET/sec
```

while most keys receive:

``` text
10 GET/sec
```

The shard containing the hot key can become CPU or network constrained.

The rates above are hypothetical, not an achievable throughput claim. A hot key can dominate CPU time or network bandwidth even if its request count is not the largest. Measure execution cost, response sizes and request distribution together.

------------------------------------------------------------------------

## 14. More Shards Do Not Split One Key

Suppose:

``` text
Database = 8 shards
```

One key receives:

``` text
90% of all operations
```

That key still maps to one logical partition.

Increasing to:

``` text
16 shards
```

does not divide one key into sixteen keys.

Application/data-model redesign may be required.

Consider request coalescing or bounded application-local caches for reads (with explicit freshness and invalidation), and a carefully designed partitioned counter or collection for writes. Splitting a counter changes read/aggregation and atomicity semantics; validate against business requirements. Do not redirect workloads to replicas without supported routing and an approved consistency contract.

------------------------------------------------------------------------

# Part 7 --- Hot Partitions

## 15. Hot Key vs Hot Partition

Hot key:

``` text
one/few keys dominate traffic
```

Hot partition:

``` text
many keys mapping to the same shard collectively dominate traffic
```

A hot partition can be caused by:

``` text
hash-tag design
tenant concentration
workload skew
application partitioning
large collections
```

------------------------------------------------------------------------

## 16. Tenant Skew

Suppose:

``` text
Tenant A = 70% traffic
Tenant B = 10%
Tenant C = 10%
Tenant D = 10%
```

Keys:

``` text
cache:{tenant-A}:...
```

If all Tenant A keys intentionally share one tag, one logical slot can
become extremely hot.

Hash-tag design must consider tenant size.

For example, a tag of `{tenant-A:bucket-07}` can group data within a deterministic bucket while distributing a large tenant across buckets. Design for the largest projected tenant, not the average. Test cross-bucket reads, deletes, transactions and consistency; a tenant-wide transaction may no longer be possible.

------------------------------------------------------------------------

# Part 8 --- Key Count vs Workload Balance

## 17. Equal Key Counts Can Still Be Imbalanced

Example:

``` text
Shard 1 = 1,000,000 keys
Shard 2 = 1,000,000 keys
Shard 3 = 1,000,000 keys
Shard 4 = 1,000,000 keys
```

Looks balanced.

But:

``` text
Shard 1 = 80,000 ops/sec
Shard 2 = 10,000 ops/sec
Shard 3 = 10,000 ops/sec
Shard 4 = 10,000 ops/sec
```

Workload is not balanced.

------------------------------------------------------------------------

## 18. Equal Ops Can Still Hide Memory Skew

Example:

``` text
Shard 1 = 20 GB
Shard 2 = 5 GB
Shard 3 = 5 GB
Shard 4 = 5 GB
```

Possible causes:

``` text
large keys
uneven value size
large collections
tenant skew
```

Distribution analysis must consider:

``` text
key count
memory
operations
CPU
network
latency
```

------------------------------------------------------------------------

# Part 9 --- Multi-Key Commands

## 19. Why Multi-Key Operations Need Review

A command that works against a standalone Redis instance may fail or have different semantics when multiple slots are involved. The following summarizes typical documented Redis Software behavior for a sharded database; also check the installed release, modules and specific command.

| Operation | Standard proxy, OSS Cluster API disabled (ordinary database) | OSS Cluster API enabled |
| --- | --- | --- |
| MGET, EXISTS | Supported across shards | Same slot for native multi-key command |
| MSET, DEL, UNLINK, TOUCH | Supported across shards | Same slot for native multi-key command |
| RENAME, COPY (where supported) | Same slot | Same slot |
| Multi-key transaction / Lua script | Same slot; declare script keys explicitly | Same slot; declare script keys explicitly |

Active-Active has additional constraints: for example, MSET, DEL and UNLINK require same-slot keys even with the OSS Cluster API disabled, whereas MGET, EXISTS and TOUCH can span slots. Consult the [multi-key command support matrix](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/) for details, including module operations such as JSON.MGET (cross-shard behavior can produce incomplete results).

Cross-shard proxy fan-out is not a globally atomic write or a guaranteed consistent point-in-time multi-key read (see [the resharding FAQ](https://redis.io/faq/doc/2aur5jkvx8/what-needs-to-be-checked-before-resharding-a-redis-enterprise-database)). A cluster-aware client might explicitly split a request by slot, but the resulting multiple commands are not one atomic operation and can partially succeed. Never assume retries of writes are safe after a timeout or partial completion. Test exact results, missing keys, errors, partial failures, ACLs and retry behavior in a disposable database.

With OSS Cluster API, use a supported cluster-aware client that handles MOVED and ASK, validates TLS on advertised proxy addresses and refreshes the topology appropriately. Do not blindly retry CROSSSLOT; correct the key grouping or operation. TRYAGAIN during migration may warrant a bounded retry only when the operation is known to be retry-safe. A per-node SCAN in cluster-aware mode is not a cluster-wide inventory; use topology-aware bounded tooling if an inventory is needed.

------------------------------------------------------------------------

## 20. Same-Slot Design

Keys:

``` text
profile:{1001}
cart:{1001}
preferences:{1001}
```

share one tag.

This can make same-slot operations possible where required.

But the tradeoff is intentional concentration of related keys.

Ask:

``` text
How many keys per tag?
How much traffic per tag?
How much memory per tag?
Can one customer become huge?
```

Same-slot means the same logical slot, not merely the same current physical shard. Keys sharing a physical shard today may separate after resharding. For scripts, pass every accessed key in KEYS, follow supported scripting/transaction restrictions, and keep the amount of work bounded. Test same-slot enforcement on the actual sharded mode.

------------------------------------------------------------------------

# Part 10 --- Key Naming and Distribution

## 21. Good Key Naming

Chapter 03 introduced:

``` text
<service>:<entity>:<id>:<attribute>
```

Example:

``` text
checkout:cart:1001
```

For intentional hash-tag design:

``` text
checkout:cart:{1001}
checkout:cart-items:{1001}
```

Only introduce braces when co-location is an intentional architectural
requirement.

Use a stable, validated ID encoding that cannot inject brace characters; document UTF-8 or other exact byte encoding across client languages. Use opaque synthetic IDs in tutorials; Redis keys can be exposed in diagnostics, logs and snapshots. A namespacing prefix outside braces does not isolate slot placement when the same tag is reused.

------------------------------------------------------------------------

## 22. Avoid Low-Cardinality Tags

Potentially dangerous:

``` text
{prod}
{cache}
{users}
{global}
```

If thousands or millions of keys share one tag, they intentionally share
one slot.

Prefer high-cardinality distribution dimensions where appropriate:

``` text
{customer:1001}
{customer:1002}
{customer:1003}
```

**Do not change a live database's hash policy to fix a hot tag.** Redis Software custom hashing uses ordered PCRE rules with a named capture group `tag`; an unmatched key may be rejected unless the configured implicit-shard-key behavior permits hashing the whole key. Some hashing-policy changes require or trigger database flushing. Review the exact release documentation and vendor guidance; migrate to a separately provisioned database using a validated backup/import or other supported synchronization and cutover strategy rather than experimenting with live policy changes.

------------------------------------------------------------------------

# Part 11 --- Distribution Baseline

## 23. What to Measure

For each shard capture:

``` text
key count
memory
ops/sec
CPU
network
latency
large keys
hot keys
```

Example:

  Shard     Keys   Memory   Ops/sec   CPU
  ------- ------ -------- --------- -----
  P1        1.1M    10 GB       12K   30%
  P2        1.0M     9 GB       11K   28%
  P3        1.0M    10 GB       45K   88%
  P4        1.1M    10 GB       13K   32%

P3 needs investigation.

Use comparable observation windows and metric definitions: request rate in ops/s, throughput in bytes/s, used memory in bytes or GiB, CPU normalized consistently, p95/p99 latency with units and sample count. Compare primary shards separately from replicas, and correlate the timestamped shard-to-node mapping with node/proxy metrics. Key counts alone cannot establish balance. Do not sum percentile latencies or treat node CPU as shard CPU. Use redacted examples and aggregate telemetry; mark unavailable dimensions as unknown.

------------------------------------------------------------------------

# Part 12 --- Resharding

## 24. What Is Resharding?

Resharding changes which primary shards own key ranges; the platform moves data as necessary while maintaining its routing map. For example, an approved transition from two primary shards to four increases partitions, not the number of logical slots under unchanged hashing rules.

Redis Software clustering guidance permits increasing the primary shard count by integer multiples of the existing count, subject to exact version, configuration, capacity and license constraints, and does not offer a general in-place reduction or disabling of clustering. A [vendor FAQ on shard-count reduction](https://redis.io/faq/doc/14w9ge7v9r/how-to-reduce-the-number-of-shards-in-a-redis-enterprise-database) describes doubling specifically; use doubling as a conservative planning example and resolve any discrepancy against the installed release and vendor support before selecting a target. Capacity for primary and replica copies is required.

To reduce shard count, plan a supported migration to a new smaller database with verified synchronization, restore/cutover and rollback arrangements. Do not treat reducing the shard count as an ordinary in-place rollback.

------------------------------------------------------------------------

## 25. Resharding Is an Operational Event

Potential impacts include:

``` text
data movement
network traffic
CPU
memory
background work
temporary latency
replica work
```

Plan and observe resharding.

Do not treat it as:

``` text
change shard count and forget
```

Redis Software can create/synchronize new shards, trim migrated ranges, perform cleanup and defragmentation, and undertake failover work during the operation. Allow temporary memory, CPU, disk/persistence and replication/network headroom. Resharding is not safely interruptible; never forcibly cancel it or restart shard processes to reverse it. If SLOs degrade, stop subsequent changes, mitigate workload and escalate to support using the approved contingency procedure.

------------------------------------------------------------------------

## 26. When Resharding Can Help

Potential reasons:

``` text
dataset growth
sustained shard CPU pressure
throughput growth
memory distribution
capacity expansion
```

But first rule out:

``` text
single hot key
bad hash tags
large key
expensive commands
application retry storm
```

Use measured sustained pressure across several primaries and a capacity model for the largest shard/failure domain. Establish a baseline, simulate or test the intended change at representative data volume, and distinguish proxy/node bottlenecks from partition throughput.

------------------------------------------------------------------------

## 27. When Resharding May Not Solve the Problem

Scenario:

``` text
one key = 60% traffic
```

Adding shards does not split that key.

Scenario:

``` text
all keys use {global}
```

Adding shards does not improve distribution until the key design
changes.

Resharding may change which primary owns the hot slot but cannot break up its same-slot group. Investigate workload skew and expensive operations before increasing infrastructure capacity.

------------------------------------------------------------------------

# Hands-On Lab

## 28. Lab Safety

**Offline-first:** Section 32 is runnable using Python 3.10+ without Redis or network access. The remaining live commands are optional and require explicit approval from the owner of a dedicated, disposable non-production Redis Software database. All failure scenarios are tabletop; do not change shard count, hash policy, proxy mode, or run load generation.

For live exercises, use the standard proxied database with OSS Cluster API disabled and standard 16K hashing. Confirm endpoint, database UID, product release, database type, ACL, hash policy and slot map with the administrator using read-only management inspection (Chapters [05](05-redis-enterprise-databases-endpoints-configuration.md) and [06](06-redis-enterprise-nodes-shards-proxies-placement.md)). If these prerequisites cannot be proven, skip live exercises. Other configurations require a separately designed acceptance test.

In a fresh Bash session, follow [Chapter 02, Section 38](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables) to create the TLS-verified `redis_cli` wrapper (it already uses `-e --raw`). Use a dedicated least-privilege test account, verify the CA and hostname using `verify_tls` before sending credentials, and use no plaintext fallback. Set a random run-specific namespace only once; use the same shell and approved identity throughout.

``` bash
LAB_WRITES_APPROVED=no
RUN_ID=""
LAB_PREFIX=""
LAB_CONNECTION=""
LAB_KEYS=()

lab_init() {
  local confirmation pong
  [[ -z "$RUN_ID" ]] || { echo "Run already initialized" >&2; return 1; }
  type redis_cli verify_tls >/dev/null 2>&1 || return 1
  verify_tls >/dev/null || return 1
  pong=$(redis_cli PING) || return 1
  [[ "$pong" == PONG ]] || return 1
  read -r -p "Confirmed disposable standard-proxy 16K test DB? Type YES: " confirmation
  [[ "$confirmation" == YES ]] || return 1
  RUN_ID=$(python3 -c 'import secrets; print(secrets.token_hex(16))') || return 1
  [[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || return 1
  LAB_PREFIX="tutorial:chapter07:$RUN_ID"
  LAB_CONNECTION=$(declare -p REDIS_ARGS) || return 1
  LAB_WRITES_APPROVED=yes
}

lab_scope() {
  local key=$1 current
  [[ "$LAB_WRITES_APPROVED" == yes &&
     "$RUN_ID" =~ ^[0-9a-f]{32}$ &&
     "$LAB_PREFIX" == "tutorial:chapter07:$RUN_ID" &&
     "$key" == "$LAB_PREFIX:"* ]] || return 1
  current=$(declare -p REDIS_ARGS) || return 1
  [[ "$current" == "$LAB_CONNECTION" ]]
}

lab_new() {
  local key=$1 value=$2 reply
  lab_scope "$key" || { echo "Write guard rejected" >&2; return 1; }
  reply=$(redis_cli SET "$key" "$value" NX EX 1800) || {
    echo "Creation not confirmed; stop, do not retry or claim this key" >&2
    return 1
  }
  [[ "$reply" == OK ]] || { echo "Key not created; stop" >&2; return 1; }
  LAB_KEYS+=("$key")
  reply=$(redis_cli GET "$key") || return 1
  [[ "$reply" == "$value" ]] || { echo "Readback mismatch; stop" >&2; return 1; }
}

lab_init
```

Stop if initialization fails or any lab command returns nonzero. A successful PING is not proof of target identity; the management-plane confirmation and explicit owner approval are separate prerequisites. NX prevents overwriting existing keys, expiration bounds unattended lifetime, and only confirmed writes enter the manifest. If a write result is ambiguous, do not retry it or include that key in cleanup. Allow the TTL to expire on the isolated test database. Never reuse the run namespace in another session or share it with another writer.

------------------------------------------------------------------------

## 29. Lab 1 --- Create Distributed Keys

Create five distinct keys with no hash tags. They may land on distinct slots or collide; independent full-key hashing is not a guarantee of distinct owners.

``` bash
lab_new "$LAB_PREFIX:user:1001" A &&
lab_new "$LAB_PREFIX:user:1002" B &&
lab_new "$LAB_PREFIX:user:1003" C &&
lab_new "$LAB_PREFIX:user:1004" D &&
lab_new "$LAB_PREFIX:user:1005" E
```

Expected: five confirmed writes and readbacks. Record names only in the synthetic lab. Do not infer observed shard placement from successful SET responses. Use the offline calculator and current management slot ownership to compare predictions (Sections 32 and 34).

------------------------------------------------------------------------

## 30. Lab 2 --- Create Co-Located Keys

Create three independent keys with one shared, run-specific tag.

``` bash
lab_new "$LAB_PREFIX:profile:{$RUN_ID:1001}" profile &&
lab_new "$LAB_PREFIX:cart:{$RUN_ID:1001}" cart &&
lab_new "$LAB_PREFIX:session:{$RUN_ID:1001}" session
```

All share the tag consisting of the run ID, a colon and 1001. Confirm the same-slot design with Section 32. After all three creations succeed, read the three values in one bounded request:

``` bash
lab_scope "$LAB_PREFIX:profile:{$RUN_ID:1001}" &&
redis_cli MGET "$LAB_PREFIX:profile:{$RUN_ID:1001}" \
  "$LAB_PREFIX:cart:{$RUN_ID:1001}" "$LAB_PREFIX:session:{$RUN_ID:1001}"
```

Expected raw replies, in order: `profile`, `cart`, `session`. This shows the command works in the test deployment, not that cross-slot results are atomic. Record the observed output and mode; if any reply differs, stop and investigate.

------------------------------------------------------------------------

## 31. Lab 3 --- Multiple Tags

Create four independent tag groups using a distinct key suffix from Lab 2, so this lab never attempts to overwrite its profile key.

``` bash
lab_new "$LAB_PREFIX:detail:{$RUN_ID:1001}" A &&
lab_new "$LAB_PREFIX:detail:{$RUN_ID:1002}" B &&
lab_new "$LAB_PREFIX:detail:{$RUN_ID:1003}" C &&
lab_new "$LAB_PREFIX:detail:{$RUN_ID:1004}" D
```

The intent is to distribute independent tag values while preserving locality within a group. Distinct tags may collide in the finite slot space; compare calculated slots and observed owners rather than assuming one shard per customer.

------------------------------------------------------------------------

# Part 13 --- Slot Calculation Lab

## 32. CRC16 Demonstration

**Lab 4 — offline implementation of the OSS Cluster specification.** Save the following as `slot_demo.py` and run using Python 3.10+ (standard library only). The educational implementation accepts bytes, including binary keys; callers must encode strings explicitly. Use one non-empty tag in portable Redis Software standard-hashing designs. This is not an implementation of Redis Software custom or legacy hashing.

``` python
import binascii
import random
from collections import Counter


def crc16(data: bytes) -> int:
    """CRC16-XMODEM, implemented bit-by-bit for clarity."""
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def hash_input(key: bytes) -> bytes:
    """Select the Redis OSS Cluster hash input."""
    start = key.find(b"{")
    if start != -1:
        end = key.find(b"}", start + 1)
        if end > start + 1:
            return key[start + 1:end]
    return key


def slot(key: bytes) -> int:
    return crc16(hash_input(key)) % 16384


def test() -> None:
    assert crc16(b"123456789") == 0x31C3
    assert slot(b"user:1001") == 5712
    assert slot(b"user:1002") == 9779
    assert slot(b"user:1003") == 13842
    assert slot(b"user:{42}:profile") == 8000
    assert slot(b"cart:{42}") == 8000
    assert slot(b"foo{bar}") == 5061

    examples = {
        b"": b"",
        b"foo{}{bar}": b"foo{}{bar}",
        b"foo{bar": b"foo{bar",
        b"foo{bar}{baz}": b"bar",
        b"foo{{bar}}zap": b"{bar",
        b"}foo{bar}": b"bar",
        b"k:{\x00\xff}": b"\x00\xff",
        "café:{é}".encode("utf-8"): "é".encode("utf-8"),
    }
    for key, expected in examples.items():
        assert hash_input(key) == expected
        assert slot(key) == binascii.crc_hqx(expected, 0) % 16384

    # Cross-check the CRC routine against an independent stdlib implementation.
    rng = random.Random(7)
    for _ in range(1000):
        key = rng.randbytes(rng.randrange(0, 129))
        assert crc16(key) == binascii.crc_hqx(key, 0)
        result = slot(key)
        assert 0 <= result < 16384
        assert result == binascii.crc_hqx(hash_input(key), 0) % 16384

    print("CRC, slot, edge-case and randomized checks passed")


def distribution_demo() -> None:
    patterns = {
        "untagged": [f"user:{i}".encode() for i in range(4096)],
        "customer tags": [f"profile:{{customer:{i}}}".encode()
                          for i in range(4096)],
        "single global tag": [f"user:{{global}}:{i}".encode()
                              for i in range(4096)],
    }
    # Simulate four equal contiguous slot ranges; not a real topology map.
    for name, keys in patterns.items():
        slots = [slot(key) for key in keys]
        counts = Counter(s // 4096 + 1 for s in slots)
        result = [counts.get(primary, 0) for primary in range(1, 5)]
        assert sum(result) == len(keys)
        if name == "single global tag":
            assert len(set(slots)) == 1 and max(result) == len(keys)
        print(name, "unique slots:", len(set(slots)),
              "illustrative primary counts:", result)


if __name__ == "__main__":
    test()
    distribution_demo()
```

``` bash
python3 slot_demo.py
```

Expected output from the offline review run:

``` text
CRC, slot, edge-case and randomized checks passed
untagged unique slots: 3952 illustrative primary counts: [1023, 1023, 1025, 1025]
customer tags unique slots: 4028 illustrative primary counts: [1024, 1024, 1024, 1024]
single global tag unique slots: 1 illustrative primary counts: [0, 0, 4096, 0]
```

The first two synthetic key sets spread across the four illustrative ranges, while all 4096 global-tag keys occupy one slot. This is a deterministic distribution of synthetic *key counts*, not a performance benchmark or cluster topology test. Do not run Python with optimization flags that disable asserts.

**Optional server comparison:** `CLUSTER KEYSLOT` calculates a slot without creating a key. Redis Software permits it only when the OSS Cluster API is enabled. Do not enable that option for this lab. On an independently approved, already-configured OSS Cluster API test database, use a separately configured TLS-verified connection and a compatible client; query `CLUSTER KEYSLOT user:{42}:profile` (expected 8000). Verify TLS on any discovered proxy endpoint before connecting. Do not run the command expecting success on the normal proxy database used for the write labs. For custom/legacy policies, consult the actual configuration and vendor-supported inspection instead.

------------------------------------------------------------------------

## 33. Lab 5 --- Poor Hash-Tag Design

Create only three lightweight, synthetic keys with a common run-specific global tag. Unlike the unscoped production anti-pattern, including RUN_ID makes the demonstration independent of other labs.

``` bash
lab_new "$LAB_PREFIX:{$RUN_ID:global}:user:1" A &&
lab_new "$LAB_PREFIX:{$RUN_ID:global}:user:2" B &&
lab_new "$LAB_PREFIX:{$RUN_ID:global}:user:3" C
```

Prediction: all map to one slot. If millions of keys shared a single tag in a real application, those keys would stay in one primary partition despite a larger shard count. Do not create such a workload in the lab.

------------------------------------------------------------------------

# Part 14 --- Distribution Inspection

## 34. Inspect Database Topology

Run only on an authorized management node using a scoped administrative identity, separate from the data-plane lab shell, with the already-confirmed numeric UID. See [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md) for topology and [Chapter 05](05-redis-enterprise-databases-endpoints-configuration.md) for read-only projected REST inspection.

``` bash
rladmin status databases
```

Identify the intended database by UID, not a name substring. Enter that UID from the authorized inventory, then inspect its shards:

``` bash
read -r -p "Confirmed database UID: " DB_UID
if [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status shards db "db:$DB_UID"
else
  echo "Invalid database UID; no command run" >&2
fi
```

Record timestamp, database UID, primary and replica shard IDs, roles, nodes, status, primary slot ranges, hash policy and API mode. Check the installed version's status columns and management APIs; a slot-range display is not proof of replica synchronization or full slot coverage. Redact customer identifiers and secrets; do not run unsupported `rladmin info shard`. For a stable standard 16K map, match calculated slots to current primary ranges. Compare with observed application behavior only where authorized; do not send application commands directly to internal shard processes.

------------------------------------------------------------------------

## 35. Build Shard Metrics Table

Build a table using the same time window and aggregation for each primary; collect replica health and resource utilization in a separate table.

| Primary shard | Node | Keys | Used memory (GiB) | Ops/s | CPU (%) | Network in/out (MiB/s) | p99 latency (ms) |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
| P1 | unknown | — | — | — | — | — | — |
| P2 | unknown | — | — | — | — | — | — |

Fill from supported metrics for the installed release. Mark missing metrics unavailable, not zero. Record the sample interval, role, topology and any migration or failover during the interval. Compare against historical baseline and application SLO.

------------------------------------------------------------------------

## 36. Ratio Analysis

Illustration: if the highest shard CPU is 90% and the lowest is 25%, maximum-to-minimum CPU is 3.6x. When the minimum is zero, report the ratio as undefined; when values are missing, report unknown. A maximum-to-mean ratio and per-shard absolute utilization complement this measure. Apply the same method to memory and operations with consistent units. A high ratio on an otherwise idle database is not necessarily an incident; sustained saturation and SLO impact matter. Baseline alert conditions rather than setting universal thresholds.

------------------------------------------------------------------------

# Part 15 --- Hot-Key Investigation

## 37. Symptoms

Potential hot-key symptoms:

``` text
one shard high CPU
one shard high network
database latency spikes
overall database CPU moderate
high command rate against a narrow key set
```

------------------------------------------------------------------------

## 38. Investigation

1. Identify the hot shard and time window using supported primary-shard/node metrics. Correlate requests, CPU, response bytes, p99, errors and replication.
2. Examine aggregate command mix and redacted application telemetry. Sample only an approved bounded set of candidate key patterns; avoid logging values and PHI.
3. For approved known candidate keys, MEMORY USAGE can estimate size (sampling costs depend on value type); OBJECT FREQ is an approximate LFU counter and only meaningful with an LFU policy. Neither substitutes for measured request rate.
4. A bounded SLOWLOG GET 10 on a supported, authorized endpoint can help identify slow command execution, not network latency or all hot keys. Slowlog entries may contain sensitive arguments; restrict and redact output. The HOTKEYS command family was introduced in Redis OSS 8.6; verify exact Redis Software version, command support, privileges and operational overhead before any approved limited tracking session.
5. Validate tag cardinality and tenant concentration; measure individual requests and distinguish expensive commands from high-frequency small commands.

Avoid full keyspace scans, KEYS, MONITOR, unbounded sampling or enabling new instrumentation during saturation. Do not assume a proxy command sees each physical shard or a complete set of hot keys. Use the product's supported observability workflow.

------------------------------------------------------------------------

# Part 16 --- Big Key vs Hot Key

## 39. Big Key

A big key consumes unusually large memory or contains many elements.

Example:

``` text
one Hash with 5 million fields
```

Large collections can consume memory, block expensive operations or produce large responses. Measure a known candidate in a controlled manner; never construct the illustrative five-million-field hash to demonstrate this.

------------------------------------------------------------------------

## 40. Hot Key

A hot key receives unusually high request volume.

Example:

``` text
one 100-byte String read 100,000 times/sec
```

A key can be:

``` text
big but cold
small but hot
big and hot
small and cold
```

These require different remediation.

A high request count is not the only definition of hotness; expensive commands and large response bytes can make a key hot by CPU or network contribution. Both rates and sizes shown here are illustrative, not benchmark results.

------------------------------------------------------------------------

# Failure Injection (Tabletop Only)

Discuss the following hypothetical cases using synthetic examples and offline calculations. Do not create large datasets, generate load, change configuration, interrupt a live reshard, or induce failures in any environment as part of this chapter.

## 41. Failure 1 --- Global Hash Tag

Scenario:

``` text
cache:{global}:1
cache:{global}:2
...
cache:{global}:10000000
```

Expected architectural result:

``` text
intentional slot concentration
```

Remediation:

``` text
redesign tag dimension
```

not merely:

``` text
add shards
```

------------------------------------------------------------------------

## 42. Failure 2 --- Hot Tenant

Scenario:

``` text
tenant:{A}:*
```

Tenant A represents:

``` text
75% traffic
```

Even though other tenants distribute independently, Tenant A's
intentionally co-located workload may become a hotspot.

Possible design review:

``` text
Does all Tenant A data need same-slot semantics?
Can the tenant be partitioned further?
Can high-volume objects use a different model?
```

------------------------------------------------------------------------

## 43. Failure 3 --- Hot Global Configuration Key

Scenario:

``` text
config:global
```

receives enormous read traffic.

Potential remediation patterns depend on application requirements and
can include:

``` text
application-local caching
request reduction
data-model changes
read distribution strategies supported by architecture
```

Do not assume shard-count increase solves it.

If local caching is used, define maximum acceptable staleness, invalidation and fallback behavior; avoid a synchronized cache-expiry stampede. Use bounded coalescing/retries and preserve authorization and tenant isolation.

------------------------------------------------------------------------

## 44. Failure 4 --- Large Multi-Key Request

A hypothetical multi-key read of 100,000 values averaging 1 KiB would return approximately 97.7 MiB of payload before protocol, key, client-buffer and allocation overhead. Cross-shard fan-out can increase proxy/network and client work. Do not execute this request in the lab.

Set measured limits on keys/request, estimated request and response bytes, concurrency and total deadline. Chunk by slot when the API requires it, and test partial failures and read consistency. Smaller batches trade overhead for bounded memory and latency; benchmark in isolation with an approved workload envelope.

------------------------------------------------------------------------

## 45. Failure 5 --- Resharding During Existing Saturation

Scenario:

``` text
Shard CPU = 95%
Network = 90%
Database latency already elevated
```

Immediately resharding may add background work and data movement.

First:

``` text
stabilize workload
identify hotspot
review headroom
create change plan
```

If resharding is already running, do not forcibly interrupt it. Mitigate workload pressure, stop additional changes, monitor progress and escalate under the change plan.

------------------------------------------------------------------------

# Troubleshooting

## 46. One Shard High CPU

Check:

``` text
ops/sec per shard
hot keys
command mix
key distribution
hash tags
large keys
tenant traffic
```

Do not stop at node CPU.

Correlate shard CPU with workload pressure, latency SLO and node/proxy capacity. Check one key versus many keys sharing a hash tag. Apply approved traffic shaping or application request reduction first when needed; never issue broad key scans or unbounded commands as diagnostics.

------------------------------------------------------------------------

## 47. One Shard High Memory

Check:

``` text
key count
value sizes
big keys
collections
tenant concentration
hash tags
TTL behavior
```

High memory does not necessarily mean high request rate.

Separate memory used by the dataset from replica and transient/fragmentation overhead as supported by the metrics. Check per-shard memory limits, eviction counters, TTL and write failures. Do not clear customer keys or change eviction policy without business/data-owner approval.

------------------------------------------------------------------------

## 48. One Shard High Network

Check:

``` text
large GET values
large range queries
hot reads
large multi-key responses
replication/recovery activity
```

Distinguish ingress/egress data traffic from replication, migration and backup traffic, including proxy and node NIC saturation. Compare response size and concurrency against the application profile.

------------------------------------------------------------------------

## 49. Database Slow After Adding Nodes

Check:

``` text
Did database shard count change?
Was data redistributed?
Is the bottleneck a hot key?
Is one shard still saturated?
Did application traffic change?
```

Adding infrastructure does not automatically alter application key
distribution.

Verify eligible capacity, primary and replica placement, endpoint/proxy policy and any platform redistribution tasks. Changes to node placement can move primary processes without splitting the keyspace further.

------------------------------------------------------------------------

## 50. Database Slow After Adding Shards

Check:

``` text
Did resharding complete?
Is traffic concentrated by hash tags?
Is there a single hot key?
Are commands expensive?
Is the client bottlenecked?
Is network saturated?
```

More shards cannot repair every application design issue.

If resharding is ongoing, follow the change runbook; do not force cancellation. Confirm clients refresh supported topology and reconnect correctly. Verify both steady-state distribution and post-change SLOs before declaring success.

------------------------------------------------------------------------

# Part 17 --- Sharding Design Review

## 51. Questions for Developers

Before approving key design:

``` text
Are hash tags used?
Why?
What is the tag cardinality?
What is maximum traffic per tag?
What is maximum memory per tag?
Can one tenant become disproportionately large?
Are multi-key operations required?
Can multi-key operations be redesigned?
What happens when shard count increases?
```

For a large customer, document projected peak memory, throughput and response bytes for the largest tag; test collisions, remapping, cross-slot operations, retry behavior, security and key migration. Review the application-level consistency trade-offs for partitioning.

------------------------------------------------------------------------

## 52. Hash-Tag Approval Template

``` text
Key pattern:
Hash tag:
Reason:
Required commands:
Expected keys/tag:
Expected memory/tag:
Expected ops/sec/tag:
Largest tenant/tag:
Failure mode:
Scaling plan:
Owner:
```

If the team cannot explain why braces are present in the key name, the
hash-tag design should be reviewed.

Also capture installed Redis Software version, hashing policy, proxy/API mode, tag encoding and cardinality, collision risk, largest projected tag, steady-state and failure headroom, cross-slot command semantics, monitoring and test evidence, change/recovery strategy, application/data owner and DBRE approval.

------------------------------------------------------------------------

# Part 18 --- Resharding Change Runbook

## 53. Pre-Change

Capture:

``` text
database
current primary shards
target primary shards
dataset size
memory
ops/sec
CPU per shard
network
latency
replication state
node capacity
cluster headroom
hot-key analysis
hash-tag analysis
rollback/contingency
```

Required gates: supported target primary count and operation for the installed release; verified cluster/DB health and replica placement, eligible nodes and shard/license limits; capacity for every new primary and replica plus transient movement, fragmentation and persistence overhead; SLO thresholds and abort-before-start conditions; tested backup/restore or alternate-database migration, data-owner approval, change window, owner and escalation path. Do not assume replica memory or temporary work is free. Document whether the database can meet its failure-domain capacity requirements while the operation runs. A shard-count reduction is not a supported general rollback.

------------------------------------------------------------------------

## 54. Validate the Reason

Acceptable evidence might include:

``` text
sustained distributed CPU pressure
dataset growth across shards
capacity model requiring more partitions
```

Poor justification:

``` text
Redis is slow, so add shards
```

Compare observed vs forecast demand, largest tag/key footprint and workload distribution. Approve a measurable expected improvement (for example peak p99 and primary CPU), with representative workload evidence, rather than adding shards merely because a database is slow. If a single hot key or partition dominates, prefer correcting the access pattern first.

------------------------------------------------------------------------

## 55. During Change

Monitor:

``` text
database state
shard state
data movement
node CPU
node memory
network
latency
errors
replication
application health
```

Use the supported Redis Enterprise procedure for your release.

Use the supported management workflow, record the operation ID/status and timestamps, and monitor progress plus temporary memory, persistence/disk, replication and network overhead. Coordinate workload throttling if thresholds are breached. Resharding is not safely interruptible: do not force cancellation, kill processes, or reset shard count. Pause subsequent changes and involve vendor support. Use the approved recovery/migration contingency only after confirming product-supported actions.

------------------------------------------------------------------------

## 56. Post-Change

Validate:

``` text
target shard count
healthy shard state
healthy replicas
new placement
workload distribution
memory distribution
latency
application errors
endpoint connectivity
```

Then rebuild the topology baseline.

Verify the management task completed, healthy primary/replica roles and placement, expected slot coverage without unintended overlaps or gaps, replica synchronization, endpoint identity/TLS, app canary reads/writes using synthetic test keys, functional correctness and representative p95/p99 latency, errors, evictions and workload balance. Capture baseline and post-change metrics over agreed comparable windows. Recheck persistence/backup and HA readiness. If the SLO or correctness gate fails, keep the change open and follow escalation/migration criteria; do not attempt an in-place shard-count decrease.

------------------------------------------------------------------------

# Part 19 --- Incident Runbooks

## 57. Runbook --- Hot Key / Hot Partition

``` text
1. Record incident time.
2. Identify affected database.
3. Identify hot shard.
4. Compare shard CPU.
5. Compare shard ops/sec.
6. Compare network.
7. Identify dominant command.
8. Identify candidate hot keys/namespaces.
9. Review hash-tag patterns.
10. Review tenant distribution.
11. Determine hot key vs hot partition.
12. Mitigate application amplification/retries if present.
13. Redesign key/access pattern when required.
14. Consider resharding only if workload can distribute.
15. Validate post-remediation shard balance.
```

Use the bounded observation methods in Section 38; reduce amplification using approved rate limiting/caching and verify freshness. Treat timeout or write retry ambiguity as a correctness concern, not just a performance concern. Record exact time window, database UID, mitigation owner and observed SLO recovery. Never expose raw patient/customer identifiers in evidence.

------------------------------------------------------------------------

## 58. Runbook --- Distribution Imbalance

``` text
1. Capture primary shard count.
2. Capture key count per shard where available.
3. Capture memory per shard.
4. Capture ops/sec per shard.
5. Capture CPU per shard.
6. Capture network per shard.
7. Identify outliers.
8. Check big keys.
9. Check hot keys.
10. Check hash tags.
11. Check tenant skew.
12. Check command mix.
13. Determine data skew vs workload skew.
14. Choose application, data-model, or shard-level remediation.
15. Re-baseline after change.
```

Separate live role/placement and slot map from offline slot calculation; compare the same primary observation window and quantify memory, CPU, network and request skew. Re-baseline with the same metric definitions after a change and retain before/after evidence. Escalate if a hot partition cannot fit on one primary under the agreed headroom.

------------------------------------------------------------------------

## 59. Runbook --- Multi-Key Failure

``` text
1. Capture exact command.
2. Capture all involved key patterns.
3. Determine database deployment type.
4. Determine key slots/tags where relevant.
5. Determine whether keys are co-located.
6. Check client behavior.
7. Check Redis Enterprise support for the command.
8. Reproduce in non-production.
9. Redesign keys or operation if required.
10. Add automated integration test for the sharded deployment.
```

Record the error class (CROSSSLOT, MOVED, ASK, TRYAGAIN, timeout, ACL, unsupported command) and whether any execution may already have succeeded. Fix cross-slot grouping instead of blindly retrying. Use a supported TLS-verifying cluster client for redirects only in OSS Cluster API mode; use bounded operation-aware retries for retry-safe transient failures. Proxy/client splitting can partially succeed; application reconciliation and idempotency must be designed before retrying ambiguous writes. Include same-slot, different-slot, missing-key and failure tests.

------------------------------------------------------------------------

# Part 20 --- Production Acceptance

## 60. Sharding Acceptance Checklist

-   [ ] Primary shard count documented.
-   [ ] Replication documented.
-   [ ] Key naming standard documented.
-   [ ] Hash-tag use documented.
-   [ ] Hash-tag cardinality reviewed.
-   [ ] Maximum traffic per tag reviewed.
-   [ ] Maximum memory per tag reviewed.
-   [ ] Multi-key commands inventoried.
-   [ ] Multi-key behavior tested against target deployment.
-   [ ] Per-shard CPU monitoring available.
-   [ ] Per-shard memory monitoring available.
-   [ ] Per-shard operations monitoring available.
-   [ ] Per-shard network monitoring available.
-   [ ] Hot-key investigation procedure available.
-   [ ] Big-key investigation procedure available.
-   [ ] Tenant-skew risk reviewed.
-   [ ] Resharding runbook documented.
-   [ ] Cluster headroom reviewed.
-   [ ] Distribution baseline stored.
-   [ ] Post-resharding validation defined.

- [ ] Installed release, hashing policy, legacy/custom rules, proxy/API mode and command-compatibility evidence captured.
- [ ] Largest tag and tenant load modeled, including slot collisions and primary/failure-domain headroom.
- [ ] Cross-slot command atomicity, partial failure, retry and data-privacy acceptance signed off.
- [ ] Resharding feasibility, non-interruptibility, contingency and supported migration/reduction strategy documented.

These checks are release- and environment-specific acceptance gates, not assertions of completed live validation.

------------------------------------------------------------------------

# Knowledge Validation

## 61. Questions

You should be able to answer:

1.  Why does Redis use sharding?
2.  What is the difference between sharding and replication?
3.  What is deterministic key placement?
4.  How many hash slots are used by the Redis Cluster-compatible slot
    model?
5.  What is the conceptual slot calculation?
6.  What is a Redis hash tag?
7.  Which portion of `cart:{customer:1001}` is used as the hash tag?
8.  Why would an application intentionally co-locate keys?
9.  Why can `{global}` be dangerous?
10. Why can low-cardinality tags create hotspots?
11. What is a hot key?
12. What is a hot partition?
13. Why does adding shards not split a single hot key?
14. Why can equal key counts still produce unequal CPU?
15. Why can equal operations still produce unequal memory?
16. Why must multi-key commands be tested against the target deployment?
17. What is resharding?
18. Why is resharding an operational event?
19. When can resharding help?
20. When may resharding fail to solve latency?
21. What is the difference between a big key and hot key?
22. Why should hash-tag use require design review?
23. What should be monitored during resharding?
24. Why should topology be re-baselined after resharding?
25. Why should workload distribution be measured at shard level?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 62. Lab Completion

-   [ ] Created normal distributed key patterns.
-   [ ] Created same-tag keys.
-   [ ] Created multiple independent tag values.
-   [ ] Calculated hash slots with the educational script.
-   [ ] Demonstrated `{global}` concentration.
-   [ ] Inspected database shard topology.
-   [ ] Built shard metrics table.
-   [ ] Compared shard CPU.
-   [ ] Compared shard memory.
-   [ ] Compared shard operations.
-   [ ] Reviewed hot-key symptoms.
-   [ ] Distinguished big key vs hot key.
-   [ ] Completed global-tag failure exercise.
-   [ ] Completed hot-tenant exercise.
-   [ ] Completed hot-global-key exercise.
-   [ ] Reviewed large multi-key request risk.
-   [ ] Reviewed resharding-under-load risk.
-   [ ] Completed hash-tag design review.
-   [ ] Reviewed resharding runbook.
-   [ ] Reviewed incident runbooks.

Record separately:
- Offline: Python CRC/slot vectors, edge-case assertions, randomized cross-check and distribution simulation.
- Live optional: database UID/release, TLS/ACL/approval, hash policy, confirmed keys and replies, topology map, measurements and cleanup status.
- Tabletop: risk analysis and proposed mitigation for each of the five failure cases.

Do not mark a live item complete using an offline prediction, mocked result or a conceptual example. If a supported test cluster is unavailable, mark live acceptance deferred and preserve the evidence for the eventual environment-specific test.

------------------------------------------------------------------------

# Lab Cleanup

## 63. Cleanup Only Chapter Keys

Only clean up keys in the confirmed-creation manifest from Section 28, in the same Bash session, using the same endpoint, credentials and scope. The keys already have a 30-minute TTL. If the run is abandoned, let them expire on the disposable database rather than searching for them and deleting by pattern.

``` bash
lab_cleanup() {
  local key count exists
  [[ "$LAB_WRITES_APPROVED" == yes ]] || return 1
  # Preflight every key before deleting any.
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

Expected: each confirmed key is absent, including keys whose TTL already expired. Stop on a command error, ambiguous reply or changed endpoint; do not expand the cleanup to other keys. If UNLINK is not supported, skip deletion and allow the TTL to expire; obtain administrator guidance rather than silently falling back. Never use KEYS, broad SCAN/MATCH, FLUSHDB, FLUSHALL or wildcard deletion as proof of ownership.

After recording the cleanup status, clear credentials and connection variables and close the dedicated shell:

``` bash
unset REDISCLI_AUTH REDIS_PASSWORD REDIS_USERNAME REDIS_HOST REDIS_PORT
unset REDIS_ARGS TLS_ARGS OPENSSL_ARGS REDIS_CA_CERT REDIS_CLIENT_CERT REDIS_CLIENT_KEY
unset LAB_KEYS LAB_CONNECTION LAB_PREFIX RUN_ID LAB_WRITES_APPROVED
```

------------------------------------------------------------------------

## 64. Key Takeaways

1.  Sharding distributes a database across multiple primary shards.
2.  Replication creates redundant copies and is different from sharding.
3.  Redis uses deterministic key hashing to select logical placement.
4.  The OSS Cluster specification and standard Redis Software 16K policy use 16,384 logical slots; legacy/custom policies need separate validation.
5.  A common effective tag intentionally co-locates keys under the same hashing policy; distinct tags can collide.
6.  Hash tags should be used only for a clear architectural reason.
7.  Low-cardinality tags can defeat normal distribution.
8.  A hot key can saturate one shard even in a large cluster.
9.  A hot partition can result from many concentrated keys.
10. Equal key counts do not guarantee equal workload.
11. Equal operations do not guarantee equal memory usage.
12. Multi-key operations require explicit validation in sharded
    deployments.
13. Adding nodes does not necessarily increase the configured database primary-shard count.
14. Adding shards does not split one hot key.
15. Resharding requires evidence, capacity and supported change/recovery planning; do not force interruption or assume in-place reduction.
16. Shard-level metrics are essential for production troubleshooting.
17. Key naming is part of capacity and performance engineering.

------------------------------------------------------------------------

## 65. References

Official documentation (reviewed 2026-12-22; select the deployed release where available):

- [Redis OSS Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Redis Software clustering, hash policies and shard scaling](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Redis Software database REST object (hashing policy and configuration)](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Configure OSS Cluster API](https://redis.io/docs/latest/operate/rs/databases/configure/oss-cluster-api/)
- [Multi-key command behavior in clustered deployments](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Software FAQ: multi-key operations before resharding](https://redis.io/faq/doc/2aur5jkvx8/what-needs-to-be-checked-before-resharding-a-redis-enterprise-database)
- [Redis Software FAQ: reducing the number of shards](https://redis.io/faq/doc/14w9ge7v9r/how-to-reduce-the-number-of-shards-in-a-redis-enterprise-database)
- [Redis Software observability playbook](https://redis.io/tutorials/redis-software-observability-playbook/)
- [Redis Software database memory limits and resharding](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [rladmin status reference](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [rladmin info reference](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
- [CLUSTER KEYSLOT](https://redis.io/docs/latest/commands/cluster-keyslot/)
- [Redis Software FAQ: CLUSTER KEYSLOT availability](https://redis.io/faq/doc/1165ynamyu/the-cluster-keyslot-command-does-not-work-in-redis-enterprise-why)
- [SET (NX and EX)](https://redis.io/docs/latest/commands/set/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [OBJECT FREQ](https://redis.io/docs/latest/commands/object-freq/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [HOTKEYS (version-specific)](https://redis.io/docs/latest/commands/hotkeys/)

Version-dependent points are explicitly called out in the chapter. Offline tests cannot prove server-side command compatibility, live slot ownership, resharding feasibility or production performance.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 08 --- Replication Architecture & Primary/Replica Behavior](08-replication-architecture-primary-replica-behavior.md)**

Chapter 08 will cover:

-   replication architecture
-   primary and replica lifecycle
-   replication lag
-   synchronization
-   failover
-   data-loss windows
-   consistency implications
-   replica placement
-   degraded redundancy
-   replication monitoring
-   failure injection
-   production replication runbooks
-   HA acceptance testing
