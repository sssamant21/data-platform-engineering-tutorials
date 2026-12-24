# Chapter 11 — TTL, Expiration & Cache Freshness Engineering

[← Previous · 10](10-architecture-inspection-foundation-acceptance-lab.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 12 →](12-cache-aside-pattern.md)

Focus on TTL commands, replacement and jitter. Continue to [Chapter 19](19-redis-ttl-strategy-expiration-engineering-data-freshness.md) for freshness policy and namespace migration.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Foundation → Production Cache Engineering\
**Prerequisites:** Chapters [02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [04](04-redis-commands-command-semantics-safe-operations.md), and [10](10-architecture-inspection-foundation-acceptance-lab.md).\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** TTL semantics, expiration behavior, freshness design,
jitter, sliding expiration, TTL auditing, failure injection,
troubleshooting, and production acceptance

------------------------------------------------------------------------

# 1. Objective

TTL is not simply a Redis cleanup setting.

For a cache, TTL is part of the application's correctness model.

It controls:

``` text
how long cached data can remain valid
when Redis can reclaim cached objects
how often the source system is revisited
how much stale data the application may serve
whether many keys expire simultaneously
how much memory the cache consumes
```

A poor TTL design can create:

``` text
stale data
memory growth
cache misses
source-system overload
cache avalanche
unexpected persistent keys
incorrect session lifetime
unexpected key deletion
```

By the end, you should be able to:

-   Explain Redis expiration semantics.
-   Use `SET` with expiration atomically.
-   Use `EXPIRE`, `PEXPIRE`, `EXPIREAT`, and related TTL inspection
    commands.
-   Interpret `TTL` return values correctly.
-   Understand how normal `SET` replacement affects TTL.
-   Use `KEEPTTL` when appropriate.
-   Distinguish fixed TTL from sliding TTL.
-   Select TTLs from freshness requirements.
-   Apply TTL jitter.
-   Explain synchronized-expiration risk.
-   Audit cache namespaces for missing TTLs.
-   Connect TTL design to memory and source-system capacity.
-   Troubleshoot unexpected expiration.
-   Troubleshoot keys that never expire.
-   Build a production cache-freshness policy.

------------------------------------------------------------------------

# 2. Why TTL Is an Architecture Decision

TTL bounds the lifetime of a cached copy after it is written; it is not a guarantee that a copy represents the latest source version. For example, a provider directory entry cached for 24 hours can be invalid immediately after a source update. A five-minute source-to-read requirement must include source replica/ETL lag, fetch time, cache write delay, clock uncertainty, invalidation reliability, and any allowed fallback period. Cache data can also disappear earlier because of eviction, explicit deletion, failover, or application actions.

Start with business-approved freshness and failure behavior, rather than an arbitrary TTL. For healthcare data, do not treat a Redis cache as authoritative for decisions that require current clinical, access-control, or consent state. Use synthetic identifiers throughout the chapter.

**Scope and compatibility:** standard Redis Software (Redis Enterprise) database through its verified data endpoint, or standalone Redis; sharded standard proxy with OSS Cluster API disabled for the auditor. This chapter's exercises require Redis engine 7.0+ and an approved redis-py release (5.2+ API). Verify the deployed database engine version, not only the cluster software version. Redis Open Source introduction dates: `KEEPTTL` in 6.0, `GETEX` / `SET EXAT/PXAT` in 6.2, conditional `EXPIRE` options and `EXPIRETIME/PEXPIRETIME` in 7.0. Hash-field expiration (`HEXPIRE`) is a separate capability introduced in 7.4; whole-key TTL does not report field TTLs. Verify platform support. [Active-Active expiration](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/) preserves the longer deadline when participants concurrently extend the same expiry; do not apply these single-primary assumptions there.

Command fragments in Sections 3–43 are explanatory syntax, not instructions to paste into a shared or production database. Run the controlled lab only (Sections 44–58). Read-only production audit requires a separate approved identity and scope.

------------------------------------------------------------------------

# Part 1 --- Core Expiration Semantics

## 3. Atomic TTL at Creation

Use a single string write with a TTL (or `NX` for create-only semantics):

```redis
SET cache:example:profile:1001 '{"status":"active"}' EX 300
```

A successful write stores the value and its expiration together. Separate `SET` then `EXPIRE` calls can leave a persistent key if the second call fails. `SET` overwrites the existing value regardless of type; use `NX` or `XX` and an application version/invalidation protocol when overwrite is not allowed. A timeout after dispatch can mean the write succeeded: reconcile rather than blindly retry. Atomic execution is not a durability or cross-system consistency guarantee.

------------------------------------------------------------------------

## 4. Seconds vs Milliseconds

Seconds:

``` redis
EXPIRE key 300
```

Milliseconds:

``` redis
PEXPIRE key 300000
```

With `SET`:

``` redis
SET key value EX 300
SET key value PX 300000
```

Choose the precision the application actually needs.

------------------------------------------------------------------------

## 5. Absolute Expiration

Use an absolute Unix timestamp in UTC (seconds or milliseconds), not local wall-clock text:

```redis
EXPIREAT key <future-unix-seconds>
PEXPIREAT key <future-unix-milliseconds>
SET key value EXAT <future-unix-seconds>
SET key value PXAT <future-unix-milliseconds>
```

`EXPIREAT` / `PEXPIREAT` in the past (or relative `EXPIRE` / `PEXPIRE` with nonpositive duration) delete an existing key immediately. `SET EX/PX` requires positive durations; never turn an exhausted freshness budget into a write. Stored deadlines depend on server wall clock; time jumps and restore to a host with different clock can affect expiration. Maintain clock synchronization. `EXPIRETIME` / `PEXPIRETIME` return the absolute deadline (seconds/milliseconds), or -1/-2 for persistent/missing keys. Simultaneous deadlines can create correlated misses.

------------------------------------------------------------------------

# Part 2 --- TTL Inspection

## 6. `TTL`

Inspect an individual key:

```redis
TTL key
```

| Result | Meaning |
|---|---|
| Positive | Remaining seconds as an integer reported by Redis |
| 0 | Expiring imminently; not persistent |
| -1 | Exists but no expiry |
| -2 | Missing at the time of inspection |

Use `PTTL` for near-deadline checks. These are observations, not locks; a result can change before your next command. Do not treat -2 as proof that expiration caused the removal.

------------------------------------------------------------------------

## 7. `PTTL`

Use `PTTL key` for millisecond-level remaining lifetime. Values >= 0 identify an expiring key; -1 and -2 have the same meanings as `TTL`. Redis generally stores expiration deadlines with millisecond precision; this does not make network observation or active deletion millisecond-exact. A deadline can have passed before the next read.

------------------------------------------------------------------------

## 8. Persistent Key

A key with no expiry is persistent as far as TTL is concerned. This does not mean it is durable across restart, immune to eviction, or guaranteed to exist forever. A `TTL` result of -1 in a TTL-required namespace is a policy finding, not permission to mutate it. The disposable lab deliberately demonstrates this condition and removes the test key.

------------------------------------------------------------------------

## 9. Missing Key

A result of -2 means the key is absent at the instant of inspection. A missing record can be caused by expiry, explicit deletion, eviction, never having been cached, or a different endpoint/key. Check context; don't infer cause from TTL alone.

------------------------------------------------------------------------

# Part 3 --- `SET` and TTL Replacement

## 10. TTL Can Be Lost on Replacement

A normal successful `SET` replacement clears the previous timeout. In-place updates such as `INCR`, `HSET`, and `LPUSH` preserve a timeout on an existing key (but may create a persistent key if it is absent). Failed conditional writes do not alter the existing entry. The lab contrasts a TTL-losing update with an explicit expiry-preserving update. For application writes, consider source-version fencing to prevent a delayed fill from replacing a newer value.

------------------------------------------------------------------------

## 11. Preserve TTL

For an existing, already-expiring string, preserve its deadline with:

```redis
SET cache:example:item value3 XX KEEPTTL
```

`XX` prevents creating a missing key. `KEEPTTL` does not repair an existing persistent key; without XX, it can also create a persistent key. Verify the entire write path (including initial creation, migration and fallback), rather than treating KEEPTTL as a TTL policy enforcement mechanism.

------------------------------------------------------------------------

## 12. Reset TTL

Refresh from the authoritative source and write with a newly computed TTL using a single `SET ... EX` or `SET ... PX` command. Reset the freshness deadline only when the source version and retrieval timestamp qualify; copying an existing cached value back with a new TTL does not refresh source data.

------------------------------------------------------------------------

# Part 4 --- Conditional Expiration

## 13. `EXPIRE NX`

On Redis engine 7.0+, `EXPIRE key 300 NX` attaches a timeout only when an existing key is persistent. Integer reply 1 means applied; 0 means not applied (condition failed or key absent). This is not `SET NX`, which tests key absence. Use only after the owner approves remediation; an existing persistent key may be intentional.

------------------------------------------------------------------------

## 14. `EXPIRE XX`

On Redis engine 7.0+, `EXPIRE key 300 XX` changes expiration only when the existing key has a timeout. An existing persistent key or a missing key returns 0. It does not ensure that the data is current; use a source-version or generation check when needed.

------------------------------------------------------------------------

## 15. `EXPIRE GT` and `LT`

On Redis engine 7.0+, `EXPIRE key 600 GT` extends an existing deadline only if the proposed deadline is later; `EXPIRE key 30 LT` shortens only if earlier. A persistent key behaves as having infinite lifetime: GT cannot attach a finite deadline, and LT can. Missing keys return 0. Do not combine conditional options in these examples; check the precise supported syntax for your engine. Compare absolute deadlines relative to the time of execution, not only the original configured TTL. Avoid nonpositive durations: successful application can delete immediately.

------------------------------------------------------------------------

# Part 5 --- `PERSIST`

## 16. Remove Expiration

The `PERSIST key` command removes an expiry and returns 1 if it did so, or 0 if the key was missing or already persistent. It does not persist data to disk. In a TTL-required namespace, restrict the command by ACL and application design; demonstrate only in the disposable lab. ACLs cannot generally enforce that every allowed SET contains EX/PX, so application tests and audits remain necessary.

------------------------------------------------------------------------

# Part 6 --- Expiration Internals

## 17. Expiration Is Not Just a Background Timer per Key

Redis does not need one operating-system timer for every expiring key.

At a conceptual level, expiration is handled through mechanisms that
identify expired keys during access and through active expiration work.

The implementation has evolved across Redis releases.

The operational lesson is:

> Do not design capacity assuming millions of expirations have zero CPU
> cost.

------------------------------------------------------------------------

## 18. Passive / Access-Time Expiration Concept

When a key is accessed, Redis can recognize that its expiration time has
passed and treat it as expired.

Conceptually:

``` text
client requests key
       |
       v
expiration checked
       |
   +---+---+
   |       |
valid    expired
   |       |
return   remove/treat absent
```

------------------------------------------------------------------------

## 19. Active Expiration Concept

Active expiration periodically discovers timed-out keys even if no client reads them. An expired key may be logically inaccessible before all its underlying memory is reclaimed. The implementation and work budgets vary by engine release; do not change engine internals from a generic tutorial. Correlate expiration activity, CPU, latency, memory, and source traffic. Deletion of a key is distinct from eviction under pressure. Standard primary/replica and Active-Active have different propagation semantics; exercise this chapter against the standard data endpoint.

------------------------------------------------------------------------

# Part 7 --- Cache Freshness

## 20. Freshness Requirement

Ask:

> How old may this cached value be before it becomes unacceptable?

Examples:

``` text
feature configuration: 30 seconds
provider directory: 15 minutes
reference code set: 6 hours
static metadata: 24 hours
```

These are examples only, not approved defaults. Allocate the observed-data age budget before choosing a TTL. For sensitive use cases, validate that stale serving is allowed at all.

------------------------------------------------------------------------

## 21. TTL Is Not the Same as Freshness Guarantee

Remaining TTL measures time until the current cache deadline, not data age. A cache filled from a lagging replica may already contain old data. A delayed writer or sliding renewal can extend staleness. Define a freshness budget from source observation/version (often an application timestamp or change sequence), include upstream lag, and reject writes that have exhausted it.

For example, if maximum accepted source age is 300 seconds and upstream lag + read/fill delay + safety allowance consume 40 seconds, the latest cache lifetime is 260 seconds. Jitter must remain inside that bound. Record observed-at/version metadata when freshness needs verification. Hard authorization, consent, or clinical correctness gates must not rely on TTL alone.

------------------------------------------------------------------------

# Part 8 --- TTL Selection Framework

## 22. Inputs

Choose TTL using:

``` text
data volatility
business stale-data tolerance
source-system capacity
cache hit-rate target
traffic volume
object size
invalidation capability
refresh capability
failure behavior
```

------------------------------------------------------------------------

## 23. Example Decision Matrix

  Data Class        Change Rate     Stale Tolerance   Example TTL Strategy
  ----------------- --------------- ----------------- -------------------------
  Dynamic status    High            Low               Short
  User preference   Medium          Medium            Moderate + invalidation
  Reference data    Low             High              Longer
  Negative lookup   Depends         Usually short     Short
  Session           Policy-driven   Strict            Session lifetime

Do not turn these categories into universal values.

------------------------------------------------------------------------

# Part 9 --- Fixed TTL

## 24. Definition

Fixed TTL:

``` text
expiration is set at creation/refresh
reads do not extend it
```

Example:

``` redis
SET cache:item:1001 value EX 300
```

Repeated reads do not reset the expiration.

------------------------------------------------------------------------

## 25. When Fixed TTL Fits

Useful when:

``` text
freshness must be bounded from the last source fetch
reads should not prolong stale data
```

This is common for cache-aside.

------------------------------------------------------------------------

# Part 10 --- Sliding TTL

## 26. Definition

Sliding expiration is usually an idle-time policy. For a string session on engine 6.2+, `GETEX session:example EX 1800` returns the value and updates expiry atomically, or returns null when absent. It is a write command, so use the primary/write endpoint and appropriate ACL; do not run it against read-only replicas. Separate GET then EXPIRE can renew a different generation of a session after replacement. GETEX does not authenticate a session or enforce a hard maximum lifetime, and can add expiration to a persistent string. Distinguish idle expiry from business session validation.

------------------------------------------------------------------------

## 27. Sliding TTL Risk

A frequently accessed key may remain indefinitely.

For:

``` text
session inactivity timeout
```

this may be correct.

For:

``` text
cached source record
```

it may allow stale data to live forever.

Do not apply sliding TTL universally.

------------------------------------------------------------------------

# Part 11 --- Absolute Lifetime + Sliding Idle Timeout

## 28. Two-Dimensional Lifetime

Example: idle timeout 30 minutes; absolute lifetime 12 hours from issuance. A successful activity renewal must use `min(now + idle_timeout, issued_at + absolute_lifetime)`. When the absolute deadline is reached, deny renewal. Validate session identity, revocation, generation, and hard deadline as part of the atomic single-key read/conditional update (or equivalent application protocol). GETEX alone is insufficient if the absolute deadline is not known or the session generation changes. Use synchronized clocks and account for clock uncertainty; expiry is not an authorization check.

------------------------------------------------------------------------

# Part 12 --- TTL Jitter

## 29. Synchronized Expiration Problem

Suppose one million cache entries are loaded at deployment time with:

``` text
TTL = exactly 3600 seconds
```

One hour later, many can expire around the same time.

Result:

``` text
cache misses surge
source database traffic surges
application latency increases
source may overload
```

This is often called a cache avalanche pattern.

------------------------------------------------------------------------

## 30. Add Jitter

Use a distribution bounded by the freshness budget. For a hard maximum of 3600 seconds, a uniform range of 3000–3600 seconds spreads deadlines across ten minutes without exceeding the budget. Positive jitter (3600–4200) is only acceptable if 4200 seconds is within the actual allowed budget. Jitter spreads correlated fills but does not eliminate stampedes on an individual popular key; combine with request coalescing, bounded source concurrency, and retry budgets.

------------------------------------------------------------------------

## 31. Example Python

Save the following dependency-free example as `ttl_policy.py`. It returns no TTL when the full budget is already consumed. Round age/reserve **up** to whole seconds before calling; all input values are whole seconds. Use the result only after checking the source version and expiry eligibility.

```python
import random

def select_ttl(max_age, age_and_reserve, spread, rng=random):
    if any(type(v) is not int or v < 0
           for v in (max_age, age_and_reserve, spread)):
        raise ValueError("nonnegative integer seconds required")
    available = max_age - age_and_reserve
    if available <= 0:
        return None
    return rng.randint(max(1, available - spread), available)

if __name__ == "__main__":
    rng = random.Random(11)  # deterministic teaching sample only
    samples = [select_ttl(3600, 40, 600, rng) for _ in range(20)]
    print("Sample min/max:", min(samples), max(samples))
```

In an application use an independently seeded random generator, check for None (do not cache), and pass the approved TTL to the client's SET with EX. A relative TTL starts at Redis execution time; the reserve must include delivery/queue delay, or use an approved absolute deadline instead.

------------------------------------------------------------------------

# Part 13 --- Negative Caching TTL

## 32. Missing Data

Cache a confirmed, authoritative not-found result using a distinguishable sentinel, not null with ambiguous meaning. Use a short, business-approved negative TTL and invalidate on successful creation. Do not cache timeouts, permission errors, throttling or upstream failures as "not found." Partition cache keys by tenant and authorization context where appropriate; never use a cached absence to bypass access checks.

------------------------------------------------------------------------

# Part 14 --- TTL and Memory

## 33. Missing TTL Causes Growth

Suppose a cache creates:

``` text
1 million new keys/day
```

and keys never expire.

Even if each key is small:

``` text
memory grows continuously
```

until:

``` text
eviction
OOM/write rejection depending on policy
capacity expansion
manual cleanup
```

TTL is part of memory lifecycle engineering.

------------------------------------------------------------------------

## 34. TTL Does Not Replace Capacity Planning

For uniform non-overlapping inserts at 100 GB/hour and four hours of retention, the nominal retained payload is roughly 400 GB. This excludes key/value encoding, allocator overhead, fragmentation, metadata, replication, client buffers and headroom. Repeated replacement, eviction, compression and workload skew change the estimate. For a standard database, separately model primary logical working-set memory and physical node memory including replica copies; check Redis Software database memory-limit semantics and shard/node placement. Treat expiration delay/bursts and failover capacity explicitly; do not add replication twice if the platform metric already includes it.

------------------------------------------------------------------------

# Part 15 --- TTL Auditing

## 35. Why Audit

Application bugs can create persistent keys even when the design
requires expiration.

Examples:

``` text
missing EX option
SET replacement removed TTL
migration script omitted expiration
manual operator write
incorrect client-library behavior
```

------------------------------------------------------------------------

## 36. Safe Namespace Scan

A read-only audit may iterate the SCAN cursor with a narrow approved MATCH pattern and modest COUNT hint, then inspect each returned key's TTL. COUNT is a hint, not a hard limit; pages can be empty while the cursor is nonzero, duplicate keys may occur, and concurrent change means the result is not a snapshot. Treat -1 as a TTL-policy finding, -2 as missing during inspection, and >=0 as expiring.

Redis Software proprietary clustering (OSS Cluster API disabled) supports SCAN across shards through the database proxy. An OSS Cluster API scan instead has shard-specific coverage; this auditor must **not** be used to claim full database coverage there. Confirm topology out of band. MATCH is a filter, not an ACL boundary; SCAN may expose names beyond key-pattern ACLs depending on configuration. Restrict the identity and audit scope; use approved isolated access or do not scan if visibility violates policy; even narrow MATCH may traverse the keyspace. Never use KEYS or an unbounded scan on a busy production database.

------------------------------------------------------------------------

# Part 16 --- Example TTL Auditor

## 37. Python Pattern

Use the shared connection example below for Section 37 (read-only identity) and Section 44 (separate disposable-lab identity). Set REDIS_HOST (certificate DNS name), REDIS_PORT (approved data endpoint), REDIS_CA (trusted CA file) and REDIS_USER (approved named data-plane user) in the shell beforehand. Do not put passwords in environment variables, code, command lines or logs. Confirm the database UID/topology and authorization independently, following Chapter 02. The typed confirmation is an operator guard, not proof of the target's isolation. Use the organization's secret provider and mTLS if required; this example uses password plus server-authenticated TLS. If the deployment requires client certificates, adapt through the approved configuration rather than disable verification. Do not run if the client or engine compatibility is unverified.

Save as `ttl_connection.py`:

```python
import os
import sys
from getpass import getpass

def connect_approved(purpose):
    import redis
    from redis.backoff import NoBackoff
    from redis.retry import Retry

    host = os.environ["REDIS_HOST"]
    port = int(os.environ["REDIS_PORT"])
    ca = os.environ["REDIS_CA"]
    user = os.environ["REDIS_USER"]
    if not host or not user or not 1 <= port <= 65535:
        raise ValueError("invalid approved connection parameters")
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise RuntimeError("interactive secured terminal required")
    expected = f"{purpose} {host}:{port}"
    if input(f"Confirm ticket, DB identity, role and scope; type {expected}: ") != expected:
        raise RuntimeError("approval not confirmed")
    password = getpass("Redis data-plane password: ")
    if not password:
        raise ValueError("password required")
    client = redis.Redis(
        host=host, port=port, username=user, password=password,
        ssl=True, ssl_ca_certs=ca, ssl_cert_reqs="required",
        ssl_check_hostname=True, decode_responses=False,
        socket_connect_timeout=2, socket_timeout=2,
        retry=Retry(NoBackoff(), 0), retry_on_timeout=False,
    )
    try:
        if client.ping() is not True:
            raise RuntimeError("PING not confirmed")
    except Exception:
        client.close()
        raise
    return client
```

Save as `ttl_audit.py`. The account must have only necessary read commands and scope (including SCAN and TTL as appropriate for the environment). This example produces aggregate counts only; it does not return key names. Review the prefix and budgets, run during an approved low-load window, and stop on latency/error pressure. The count and time ceilings bound the client work; COUNT is not a hard server reply limit, and a single network call/pipeline can overrun the soft time deadline (socket timeouts still apply). Authentication, command or timeout failures invalidate the run and must not be interpreted as zero violations.

```python
import time
from collections import Counter

def audit(client, prefix, *, max_pages=100, max_keys=2000,
          max_seconds=20, batch_size=50, count=100, pause=0.05):
    if (not isinstance(prefix, bytes) or not prefix.endswith(b":")
            or len(prefix) < 4 or any(c in prefix for c in b"*?[]\\")
            or any(c < 33 or c > 126 for c in prefix)):
        raise ValueError("approved literal ASCII prefix ending in colon required")
    if (not all(type(x) is int and x > 0 for x in
                (max_pages, max_keys, max_seconds, batch_size, count))
            or max_pages > 1000 or max_keys > 10000 or max_seconds > 60
            or batch_size > 100 or count > 200 or not 0.05 <= pause <= 1):
        raise ValueError("invalid audit budget")
    deadline = time.monotonic() + max_seconds
    cursor = pages = 0
    seen = set()
    counts = Counter()
    complete = False
    reason = "budget"
    while pages < max_pages and time.monotonic() < deadline:
        cursor, keys = client.scan(cursor=cursor, match=prefix+b"*", count=count)
        pages += 1
        # COUNT is advisory; refuse an oversized page rather than pipeline it.
        if len(keys) > 2 * max_keys:
            reason = "oversized page"
            break
        pending = []
        truncated = False
        for key in keys:
            if not isinstance(key, bytes) or not key.startswith(prefix):
                raise RuntimeError("scan returned key outside approved prefix")
            if key in seen:
                continue
            if len(seen) >= max_keys:
                truncated = True
                break
            seen.add(key)
            pending.append(key)
        for offset in range(0, len(pending), batch_size):
            if time.monotonic() >= deadline:
                truncated = True
                break
            batch = pending[offset:offset+batch_size]
            with client.pipeline(transaction=False) as pipe:
                for key in batch:
                    pipe.ttl(key)
                replies = pipe.execute()
            if len(replies) != len(batch):
                raise RuntimeError("incomplete TTL reply batch")
            for ttl in replies:
                if type(ttl) is not int or ttl < -2:
                    raise RuntimeError("unexpected TTL reply")
                bucket = ("missing" if ttl == -2 else
                          "persistent" if ttl == -1 else
                          "0-299s" if ttl < 300 else
                          "300-1799s" if ttl < 1800 else
                          "1800-3599s" if ttl < 3600 else "3600s+")
                counts[bucket] += 1
            time.sleep(pause)
        if truncated:
            break
        if cursor == 0:
            complete, reason = True, "cursor exhausted"
            break
        if len(seen) >= max_keys:
            break
        time.sleep(pause)
    return {"pages": pages, "inspected": sum(counts.values()),
            "counts": dict(counts), "cursor_exhausted": complete,
            "stop_reason": reason, "snapshot": False}

if __name__ == "__main__":
    import os
    from ttl_connection import connect_approved
    client = connect_approved("READ-ONLY TTL AUDIT")
    try:
        # Approved literal namespace, not a wildcard pattern.
        print(audit(client, os.environ["TTL_AUDIT_PREFIX"].encode("ascii")))
    finally:
        client.close()
```

Use the approved redis-py dependency; run `python ttl_audit.py` only after verifying scope. Treat the resulting counts as observations from a moving keyspace. Duplicates are de-duplicated within the bounded run. If cursor_exhausted is false, report an incomplete sample; even a complete cursor traversal is not snapshot evidence or necessarily a representative sample. Store aggregate counts, endpoint identity in the restricted change record, start/end times, budget, scope and topology; never store key names or credentials. This is read-only, not a remediation tool.

------------------------------------------------------------------------

# Part 17 --- TTL Distribution Audit

## 38. Do Not Check Only Missing TTL

Use remaining TTL bands to identify concentrated expiration deadlines, not merely average TTL. Example observed aggregate from an independent approved sampling job:

| Remaining TTL | Observed keys |
|---|---:|
| Persistent | 50 |
| 0–299 s | 10,000 |
| 300–1799 s | 100,000 |
| 1800–3599 s | 500,000 |
| 3600 s or more | 5,000,000 |

These numbers are illustrative, not the output of the bounded example in Section 37. Refine the final band (e.g., 3600–3659 s) in a separately approved analysis to detect a concentration. Keep disjoint boundaries, audit timestamp and scope; record missing-at-read separately. A TTL concentration suggests risk but does not predict the number of actual source reads.

------------------------------------------------------------------------

# Part 18 --- Expiration and Source Capacity

## 39. Cache Miss Cost

If an expired key causes:

``` text
database query
API request
Snowflake query
Elasticsearch request
expensive computation
```

expiration rate influences downstream capacity.

A Redis TTL policy is therefore also a source-protection policy.

------------------------------------------------------------------------

## 40. Model Expiration Load

For six million distinct keys with one-hour lifetime and uniformly distributed replacement, the nominal key-expiration rate is 6,000,000 / 3600 ≈ 1,667 keys/s, under steady-state assumptions. This is not necessarily source QPS: cold expired keys may never be read; hot keys may drive multiple simultaneous misses; coalescing may collapse requests; refresh-ahead may cause queries without expiry. Estimate source QPS from request rate × miss ratio × source calls per miss (after coalescing), plus refresh/write-path work. Apply retry amplification, peak/skew and source concurrency limits. Validate against measured latency and source headroom.

------------------------------------------------------------------------

# Part 19 --- Refresh-Ahead

## 41. Concept

Instead of waiting for expiration:

``` text
key expires
request misses
request waits for source
```

a system may refresh popular keys before expiry.

Conceptually:

``` text
TTL remaining below threshold
        |
        v
background refresh
        |
        v
new value + new TTL
```

------------------------------------------------------------------------

## 42. Tradeoffs

Benefits:

``` text
fewer user-facing misses
smoother source load
```

Costs:

``` text
more refresh complexity
possible unnecessary source calls
coordination requirements
race conditions
```

Use only when justified.

------------------------------------------------------------------------

# Part 20 --- Stale-While-Revalidate Concept

## 43. Conceptual Pattern

Stale-while-revalidate needs two deadlines: a soft freshness deadline and hard maximum serve deadline. Store source observation/version and deadlines with the cached value; after the soft deadline, a bounded coalesced refresh may run while the application serves explicitly permitted stale data. After the hard deadline, refuse stale serving; use an approved source fallback or fail closed. Redis physical TTL must not outlive the allowed retention deadline; eviction may remove data sooner. A cache miss or upstream failure is not permission to extend hard deadlines. Authorization, consent, and clinical correctness may prohibit stale serving altogether. Use version-aware writes to avoid delayed refresh overwriting newer data.

------------------------------------------------------------------------

# Hands-On Lab

## 44. Lab Safety

**Live execution is deferred as part of this documentation review.** The live exercise intentionally creates temporary persistent keys and therefore must use a **dedicated, disposable, non-production database**, with no customer data or other writers. Verify the database UID, endpoint, engine 7.0+, standard topology, approved change, TLS and limited lab ACL before execution. Do not reuse the read-only audit identity; lab permissions include SET, TTL/PTTL, PEXPIRETIME, EXPIRE, PERSIST, GETEX, EXISTS and UNLINK, plus connection commands. Restrict the account to the chapter namespace. Never grant administrative commands.

Set the connection variables described in Section 37 for the disposable database. Save the following as `ttl_lab.py` alongside `ttl_connection.py`. It creates a new random run namespace, uses NX for ownership, XX for replacement, bounded work (fewer than 40 keys), and cleans only the confirmed-created exact keys in a finally block. No automatic retries or pattern deletes. A timeout after creation can leave an ambiguous key; stop and have the database owner inspect/isolate the disposable database. A process kill or lost connection can bypass cleanup; the owner must account for persistent test keys and retire the disposable DB through its approved lifecycle. No production cleanup instructions are implied.

```python
import random
import time
import uuid

def require(ok, label):
    if not ok:
        raise RuntimeError("lab check failed: " + label)

def run_lab(client, rng=None):
    rng = rng or random.Random()
    prefix = f"tutorial:chapter11:{uuid.uuid4().hex}:".encode("ascii")
    owned = []
    pending = None
    results = []

    def new(suffix, seconds=300, *, milliseconds=None):
        nonlocal pending
        key = prefix + suffix.encode("ascii")
        require(key not in owned and pending is None, "fresh lab key")
        kwargs = {"nx": True}
        kwargs.update({"px": milliseconds} if milliseconds is not None
                      else {"ex": seconds})
        pending = key
        reply = client.set(key, b"value1", **kwargs)
        if reply is None or reply is False:
            pending = None
            raise RuntimeError("unexpected lab collision; stop")
        require(reply is True, "confirmed create")
        owned.append(key)
        pending = None
        return key

    def ttl(key, maximum):
        value = client.pttl(key)
        require(0 < value <= maximum * 1000, "positive bounded PTTL")
        return value

    def passed(name):
        results.append(name)

    try:
        key = new("basic", 120)
        ttl(key, 120)
        passed("EX")
        key = new("ms", milliseconds=60000)
        ttl(key, 60)
        passed("PX")
        key = new("persistent")
        require(client.persist(key) is True, "PERSIST")
        require(client.ttl(key) == -1, "persistent")
        passed("persistent")
        require(client.ttl(prefix+b"never-created") == -2, "absent")
        passed("missing")
        key = new("replace")
        require(client.set(key, b"value2", xx=True) is True, "replace")
        require(client.ttl(key) == -1, "SET removed TTL")
        passed("lost TTL")
        key = new("keep")
        deadline = client.execute_command("PEXPIRETIME", key)
        require(deadline > 0, "initial deadline")
        require(client.set(key, b"value2", xx=True, keepttl=True) is True,
                "KEEPTTL write")
        require(client.execute_command("PEXPIRETIME", key) == deadline,
                "unchanged absolute deadline")
        passed("KEEPTTL")
        key = new("refresh", 60)
        before = client.execute_command("PEXPIRETIME", key)
        require(client.set(key, b"value2", xx=True, ex=300) is True, "refresh")
        require(client.execute_command("PEXPIRETIME", key) > before, "reset")
        ttl(key, 300)
        passed("reset")
        key = new("expire")
        require(client.expire(key, 120) is True, "EXPIRE")
        ttl(key, 120)
        passed("EXPIRE")
        require(client.persist(key) is True and client.ttl(key) == -1,
                "remove deadline")
        require(client.persist(key) is False, "already persistent")
        passed("PERSIST")
        require(client.expire(key, 120, nx=True) is True, "NX applied")
        require(client.expire(key, 240, nx=True) is False, "NX rejected")
        require(client.expire(key, 240, xx=True) is True, "XX applied")
        require(client.expire(key, 30, gt=True) is False, "GT rejected")
        require(client.expire(key, 300, gt=True) is True, "GT applied")
        require(client.expire(key, 600, lt=True) is False, "LT rejected")
        require(client.expire(key, 120, lt=True) is True, "LT applied")
        passed("conditional EXPIRE")
        chosen = [rng.randint(300, 360) for _ in range(20)]
        for i, seconds in enumerate(chosen):
            key = new(f"jitter-{i}", seconds)
            ttl(key, seconds)
        # A random sample may contain ties; equality is not a failure.
        passed(f"jitter requested range {min(chosen)}-{max(chosen)}s")
        key = new("session", 30)
        before = client.execute_command("PEXPIRETIME", key)
        require(client.getex(key, ex=60) == b"value1", "GETEX")
        require(client.execute_command("PEXPIRETIME", key) > before, "renewed")
        ttl(key, 60)
        require(client.getex(prefix+b"never-created", ex=60) is None,
                "no recreation")
        passed("sliding TTL")
        # A short expiration is tested only against one owned synthetic key.
        key = new("short", milliseconds=100)
        end = time.monotonic() + 3
        while client.pttl(key) != -2:
            require(time.monotonic() < end, "bounded wait for expiration")
            time.sleep(0.05)
        passed("elapsed expiration")
    finally:
        # No pattern deletion. Only confirmed creates in this exclusive DB.
        failures = 0
        for key in owned:
            try:
                deleted = client.unlink(key)
                if deleted not in (0, 1) or client.exists(key) != 0:
                    failures += 1
            except Exception:
                failures += 1
        if pending is not None or failures:
            # Do not delete an ambiguously created/unowned key.
            raise RuntimeError("cleanup uncertain; isolate disposable DB for owner")
    return results

if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE TTL LAB")
    try:
        print("Lab observations:", run_lab(client))
    finally:
        client.close()
```

Run `python ttl_lab.py` only when the above live prerequisites are met. A nonzero exit, unsupported command, expired test key, or cleanup uncertainty is a failed/incomplete lab, not a pass. Keep the output and sanitized evidence; record exceptions without exposing credentials, values or raw production keys. Timing checks assume the small lab completes promptly; do not widen tolerances or bypass failures to force a pass.

------------------------------------------------------------------------

## 45. Lab 1 --- Basic TTL

The EX stage creates an owned key with a 120-second expiry and confirms positive PTTL within 120,000 ms. This verifies atomic string creation and bounded expiry.

------------------------------------------------------------------------

## 46. Lab 2 --- Millisecond TTL

The PX stage creates a key with a 60,000-millisecond expiry. PTTL must be positive and at most 60,000 ms; small timing differences are normal.

------------------------------------------------------------------------

## 47. Lab 3 --- Persistent Key

The persistent stage intentionally removes the expiry of an owned key and verifies TTL = -1. This is an isolated failure demonstration; persistent keys can outlive a process failure, so retire the disposable database if cleanup cannot be confirmed.

------------------------------------------------------------------------

## 48. Lab 4 --- Missing Key

The missing stage checks a never-created key in the unique run namespace and expects TTL = -2. This must not target a real customer key.

------------------------------------------------------------------------

## 49. Lab 5 --- TTL Lost by `SET`

The replacement stage uses SET XX without an expiry option against an owned expiring string and verifies TTL = -1. This reproduces the missing-expiration update defect without creating a key if it has disappeared.

------------------------------------------------------------------------

## 50. Lab 6 --- `KEEPTTL`

The KEEPTTL stage records PEXPIRETIME before and after a successful SET XX KEEPTTL and checks equality of the absolute deadline. Merely checking TTL is positive would not prove that the original deadline was preserved.

------------------------------------------------------------------------

## 51. Lab 7 --- Reset Freshness Window

The refresh stage writes a new value with EX 300 using XX; the deadline must increase from the initial 60-second expiry. In a real source cache, only a qualified source fetch should reset freshness.

------------------------------------------------------------------------

## 52. Lab 8 --- `EXPIRE`

The EXPIRE stage changes one owned key's timeout to 120 seconds, checks that the command applied, and verifies remaining lifetime.

------------------------------------------------------------------------

## 53. Lab 9 --- `PERSIST`

The PERSIST stage verifies that the first removal succeeds and that another PERSIST on the already-persistent key returns false. The cleanup manifest still owns the key.

------------------------------------------------------------------------

## 54. Lab 10 --- Conditional Expiration

The conditional stage verifies NX acceptance on a persistent key and rejection on a volatile key, XX acceptance for a volatile key, and GT/LT acceptance and rejection with deliberately separated relative deadlines. An actual engine 7.0+ lab is still necessary to prove compatibility.

------------------------------------------------------------------------

# Part 21 --- Jitter Lab

## 55. Generate TTLs

Use the offline `ttl_policy.py` sample from Section 31 to generate eligible TTLs. For the lab only, 300–360 seconds is the approved synthetic policy; no real data freshness limit is implied.

------------------------------------------------------------------------

## 56. Create Jittered Keys

The integrated lab creates 20 owned string keys with independently chosen 300–360 second TTLs using SET NX EX. Each successful create is recorded, then verified with PTTL.

------------------------------------------------------------------------

## 57. Inspect TTL Spread

The lab checks each exact owned key directly instead of sweeping a shared namespace. Requested TTLs stay within the bounds; duplicate random choices are legitimate. The sample is too small to prove a load distribution. Use the bounded read-only auditor in Section 37 for an independently authorized audit.

------------------------------------------------------------------------

# Part 22 --- Sliding Expiration Lab

## 58. Create Session

The sliding stage uses GETEX EX 60 on an owned string with a 30-second TTL, verifies the returned value, an increased absolute deadline and a bounded positive PTTL. GETEX on an absent key returns null and must not create it. The elapsed-expiration stage checks a single 100-ms key with a bounded three-second polling interval. This is an idle timeout exercise, not a secure session implementation.

------------------------------------------------------------------------

## 59. Design Question

Would you do the same for:

``` text
cache:patient:1001
```

If the cache must never be more than five minutes old from an authoritative source observation (including upstream lag):

``` text
No.
```

Repeated reads should not indefinitely preserve stale source data.

------------------------------------------------------------------------

# Failure Injection

## 60. Failure 1 --- Missing TTL

The persistent stage of the controlled lab demonstrates TTL = -1. Do not write a persistent key outside the disposable lab. If a production namespace unexpectedly lacks TTL, use the read-only investigation in Section 74; identify whether creation, migration or update logic is responsible.

------------------------------------------------------------------------

## 61. Failure 2 --- Update Removes TTL

The replacement stage reproduces a successful SET XX without expiry. Its final TTL = -1 is a deliberate defect only in the disposable database. Fix all application writers, including backfill and retry paths, before considering remediation of existing keys.

------------------------------------------------------------------------

## 62. Failure 3 --- TTL Too Short

Scenario:

``` text
source call = 200 ms
traffic = 20,000 requests/sec
TTL = 1 second
```

Potential outcome:

``` text
low hit ratio
source overload
high application latency
```

Fix is not automatically:

``` text
make TTL huge
```

Balance freshness and source capacity.

------------------------------------------------------------------------

## 63. Failure 4 --- TTL Too Long

Scenario:

``` text
business requires data within 5 minutes
TTL = 24 hours
no invalidation
```

Potential outcome:

``` text
stale application behavior
```

This is a correctness issue.

------------------------------------------------------------------------

## 64. Failure 5 --- Synchronized Expiration

Scenario:

``` text
2 million keys loaded at 01:00
all TTL = 3600
```

At approximately 02:00:

``` text
mass expiration
miss surge
source surge
```

Mitigation candidates:

``` text
TTL jitter
refresh spreading
refresh-ahead
source protection
```

------------------------------------------------------------------------

## 65. Failure 6 --- Sliding TTL Applied to Source Cache

Scenario:

``` text
source cache TTL = 5 minutes
every read resets TTL to 5 minutes
hot key read continuously
```

Result:

``` text
key may never refresh
```

Potentially severe stale-data bug.

------------------------------------------------------------------------

## 66. Failure 7 --- Negative TTL Too Long

Scenario:

``` text
user not found
negative cache TTL = 24 hours
user created 5 minutes later
```

Application may continue returning:

``` text
not found
```

until negative cache expires or is invalidated.

------------------------------------------------------------------------

## 67. Failure 8 --- TTL Without Capacity Model

Scenario:

``` text
ingestion = 50 GB/hour
TTL = 12 hours
database memory = 200 GB
```

Even though keys expire, expected retained data volume can far exceed
available memory.

TTL does not eliminate capacity engineering.

------------------------------------------------------------------------

# Troubleshooting

## 68. Cache Memory Keeps Growing

Check:

``` text
new key creation rate
TTL policy
persistent-key count
TTL distribution
average value size
eviction policy
application update path
```

------------------------------------------------------------------------

## 69. Key Disappeared Unexpectedly

Check:

``` text
TTL
expiration timestamp
application delete/invalidation
eviction
database configuration
key naming collision
```

Do not assume every missing key expired.

------------------------------------------------------------------------

## 70. Key Never Expires

Check:

``` redis
TTL key
```

If:

``` text
-1
```

review:

``` text
creation path
update path
PERSIST usage
migration
manual operations
```

------------------------------------------------------------------------

## 71. TTL Suddenly Changed

Check:

``` text
SET with new expiration
EXPIRE/PEXPIRE
application refresh
sliding expiration
migration
manual command
```

Use application logs/audit data where available.

------------------------------------------------------------------------

## 72. Source System Spikes Periodically

Correlate:

``` text
Redis expiration pattern
cache miss rate
source QPS
deployment/cache warm-up time
```

Look for synchronized TTLs.

------------------------------------------------------------------------

## 73. High Miss Rate

Check:

``` text
TTL too short
cache invalidation frequency
key naming mismatch
cache write failures
eviction
working-set size
```

TTL is only one possible cause.

------------------------------------------------------------------------

# Production Runbooks

## 74. Runbook --- Missing TTL Investigation

1. Confirm data owner, database UID, namespace, required TTL policy, change freeze and approved read-only identity.
2. Capture memory/eviction, source QPS, and latency baseline. Use the bounded auditor; mark incomplete results and respect stop thresholds.
3. Compare creation/update, migration, retry and invalidation paths; review application deployments and authorized operations.
4. Fix writer behavior and test in a disposable database. Determine whether existing persistent keys are valid and whether source version/age is known.
5. Have the owner approve a version-aware, per-key remediation plan, small batches and rollback/stop criteria. Do not blindly attach fresh TTLs to old values, run a mass expiry sweep or delete matched keys. Invalidation/refill can increase downstream load; phase it within source headroom.
6. Re-audit and compare source latency, requests, cache memory, evictions, and application freshness. Document coverage and owner acceptance.

------------------------------------------------------------------------

## 75. Runbook --- Cache Avalanche Investigation

1. Establish impact time, namespace, SLO and source capacity. Correlate expiry rate, misses, source QPS/latency/errors, Redis CPU/memory/latency and deployment/warm-up events.
2. Check eviction vs expiration; use authorized TTL histogram with recorded coverage.
3. Apply application-owned coalescing, concurrency limits, bounded backoff and approved circuit breakers. Serve stale only within explicit hard freshness limits.
4. Gradually restore cache from the authoritative source; observe source headroom. Avoid synchronized mass fills or unapproved TTL extension.
5. Test bounded jitter and refresh spreading with actual source SLO. Document mitigation, stop conditions, rollout and monitoring.

------------------------------------------------------------------------

## 76. Runbook --- Stale Cache Investigation

1. Identify approved synthetic/restricted evidence for the affected namespace, source of truth and business freshness deadline. Never log PHI or sensitive session data.
2. Compare source versions/observation metadata, not TTL alone. Account for replica/ETL delay, cache fill race, invalidation delivery, retries, and sliding TTL.
3. If correctness is at risk, use approved source fallback or fail closed; do not blindly extend TTL. Invalidate or refill only with owner-approved scope and source protection.
4. Fix the source-version/expiration protocol; test race and failure cases and confirm freshness with application evidence.

------------------------------------------------------------------------

## 77. Runbook --- TTL Policy Change

1. Define business freshness and failure behavior with the data/application owner. Determine source lag, invalidation guarantees, existing writer behavior and affected namespace.
2. Capture current hit/miss, expiry, eviction, memory, source QPS/concurrency/latency and working-set size. Model both proposed TTL and worst synchronized burst.
3. Choose a bounded jitter range, estimate replica/node headroom, test writer and source failure cases in non-production.
4. Approve rollout cohort, monitoring, thresholds, source rate limit and rollback. Apply to newly filled entries first; existing deadlines do not change automatically.
5. Stop on freshness violations, rising source errors/latency, exhaustion or unacceptable eviction; reverting writer configuration does not undo mutated deadlines or invalidations. Reconcile existing entries under an approved scoped plan.
6. Record actual SLO/freshness and capacity results before expanding.

------------------------------------------------------------------------

# Part 23 --- TTL Policy Template

## 78. Per-Namespace Policy

``` text
Namespace:
Owner:
Purpose:
Source of truth:
Positive TTL:
Negative TTL:
Jitter:
Fixed/sliding:
Absolute max lifetime:
Invalidation:
Refresh-ahead:
Maximum stale tolerance:
Expected key count:
Average object size:
Expected memory:
Source capacity:
Monitoring:
Runbook:
```

------------------------------------------------------------------------

# Part 24 --- Monitoring Requirements

## 79. Observe

Correlate application hit/miss and source request/concurrency/error/latency metrics with database key count, memory usage, CPU, latency, expiration rate, and eviction rate. Redis INFO may expose expired_keys, evicted_keys, keyspace_hits, keyspace_misses and db key/expiry metrics; exact fields and scope depend on engine, proxy and platform. Use Redis Software database/shard metrics and verify aggregation, scrape labels and reset behavior. Use rates from reset-aware counters, not differences across restarts; never sum a database total and its shards twice. Application freshness metrics should use source timestamps/versions and hard deadline violations, not only remaining TTL. Audit persistent keys and remaining-TTL distributions under a bounded, approved plan.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 80. Cache Freshness Readiness

-   [ ] Every cache namespace has an owner.
-   [ ] Source of truth documented.
-   [ ] Freshness requirement documented.
-   [ ] Positive TTL documented.
-   [ ] Negative TTL documented where applicable.
-   [ ] Fixed vs sliding behavior documented.
-   [ ] Absolute lifetime documented where required.
-   [ ] Jitter policy documented.
-   [ ] Invalidation strategy documented.
-   [ ] Refresh strategy documented.
-   [ ] Application creates TTL atomically where appropriate.
-   [ ] Update path does not accidentally remove TTL.
-   [ ] `KEEPTTL` usage reviewed.
-   [ ] `PERSIST` usage controlled.
-   [ ] Missing-TTL audit available.
-   [ ] TTL distribution audit available with approved read-only identity, bounded workload and declared coverage.
-   [ ] Working-set memory modeled.
-   [ ] Source-system load modeled.
-   [ ] Avalanche risk reviewed.
-   [ ] Stale-data risk reviewed, including upstream lag, source versions and hard serve deadline.
-   [ ] Cache-miss monitoring available.
-   [ ] Source-QPS monitoring available.
-   [ ] Missing-TTL runbook available.
-   [ ] Avalanche runbook available.
-   [ ] Stale-cache runbook available.
-   [ ] TTL change runbook available.

------------------------------------------------------------------------

# Knowledge Validation

## 81. Questions

You should be able to answer:

1.  Why is TTL a correctness decision?
2.  Why is `SET key value EX n` safer than separate `SET` and `EXPIRE`
    for cache creation?
3.  What do positive and zero `TTL` results mean?
4.  What does `TTL = -1` mean?
5.  What does `TTL = -2` mean?
6.  What happens to an existing TTL after a normal successful `SET`
    replacement?
7.  What does `KEEPTTL` do?
8.  What does `PERSIST` do?
9.  What is the difference between fixed and sliding TTL?
10. Why can sliding TTL be dangerous for source-data caches?
11. What is an absolute lifetime?
12. What is TTL jitter?
13. Why can synchronized expiration overload a source?
14. Why must jitter respect stale-data tolerance?
15. What is negative caching?
16. Why might negative TTL be shorter?
17. Why does TTL not replace memory capacity planning?
18. Why should TTL distribution be audited?
19. Why must a TTL audit tolerate disappearing keys?
20. What is refresh-ahead?
21. What is stale-while-revalidate conceptually?
22. How can an update path accidentally create persistent keys?
23. Why should cache hit/miss and source QPS be correlated?
24. What is the first step when a cache key never expires?
25. Why should a TTL change be treated as a production capacity change?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 82. Lab Completion

-   [ ] Created a key with `EX`.
-   [ ] Created a key with `PX`.
-   [ ] Verified positive PTTL and distinguished TTL = 0 from persistent.
-   [ ] Verified `TTL = -1`.
-   [ ] Verified `TTL = -2`.
-   [ ] Demonstrated TTL loss after normal `SET`.
-   [ ] Demonstrated `KEEPTTL`.
-   [ ] Reset a freshness window.
-   [ ] Used `EXPIRE`.
-   [ ] Used `PERSIST`.
-   [ ] Reviewed conditional expiration.
-   [ ] Generated jittered TTL values.
-   [ ] Created jittered keys.
-   [ ] Inspected TTL spread.
-   [ ] Demonstrated sliding expiration.
-   [ ] Completed isolated missing-TTL failure demonstration.
-   [ ] Completed isolated update-removes-TTL failure demonstration.
-   [ ] Reviewed short-TTL failure.
-   [ ] Reviewed long-TTL failure.
-   [ ] Reviewed synchronized-expiration failure.
-   [ ] Reviewed sliding-TTL stale-cache failure.
-   [ ] Reviewed negative-cache failure.
-   [ ] Reviewed capacity-model failure.
-   [ ] Reviewed all TTL runbooks.
-   [ ] Verified exact-key cleanup and recorded incomplete runs; no residual or ambiguous keys accepted.

------------------------------------------------------------------------

# 83. Lab Cleanup

The integrated lab keeps a manifest of confirmed NX creates in its unique namespace, attempts exact-key UNLINK even after a failed check, and verifies absence with EXISTS. Already-expired owned keys are valid cleanup outcomes. Stop if cleanup fails or creation is ambiguous; do not guess ownership, DEL via wildcard, use KEYS, FLUSHDB, FLUSHALL or delete arbitrary matched keys. The database owner must verify isolation and retire the disposable database through normal approval if an interruption leaves residual persistent keys. Capture cleanup outcome separately from lab observation success.

------------------------------------------------------------------------

# 84. Key Takeaways

1.  TTL is part of cache correctness, not merely cleanup.
2.  Cache freshness requirements should drive TTL selection.
3.  Atomic value-plus-expiration creation avoids persistent-key race
    conditions.
4.  `TTL = -1` means an existing key has no expiry; `-2` means the key
    is absent.
5.  Normal `SET` replacement can remove an existing TTL.
6.  `KEEPTTL` preserves expiration when that is the intended semantic.
7.  Fixed and sliding expiration solve different problems.
8.  Sliding expiration can indefinitely preserve stale source data.
9.  TTL jitter can reduce synchronized expiration and source-load
    spikes.
10. Missing TTLs can create uncontrolled memory growth.
11. A TTL does not guarantee that the database has enough memory for the
    retention window.
12. TTL distribution matters, not just average TTL.
13. Cache expiration behavior must be correlated with source-system
    capacity.
14. Negative cache entries need their own freshness policy.
15. TTL changes should be tested and monitored like production capacity
    changes.

------------------------------------------------------------------------

# 85. References

**Official Redis references** (consult the deployed engine and Redis Software command compatibility for exact support):

- [SET documentation](https://redis.io/docs/latest/commands/set/)
- [EXPIRE documentation](https://redis.io/docs/latest/commands/expire/)
- [PEXPIRE documentation](https://redis.io/docs/latest/commands/pexpire/)
- [EXPIREAT documentation](https://redis.io/docs/latest/commands/expireat/)
- [PEXPIREAT documentation](https://redis.io/docs/latest/commands/pexpireat/)
- [TTL documentation](https://redis.io/docs/latest/commands/ttl/)
- [PTTL documentation](https://redis.io/docs/latest/commands/pttl/)
- [PERSIST documentation](https://redis.io/docs/latest/commands/persist/)
- [GETEX documentation](https://redis.io/docs/latest/commands/getex/)
- [EXPIRETIME documentation](https://redis.io/docs/latest/commands/expiretime/)
- [PEXPIRETIME documentation](https://redis.io/docs/latest/commands/pexpiretime/)
- [SCAN documentation](https://redis.io/docs/latest/commands/scan/)
- [UNLINK documentation](https://redis.io/docs/latest/commands/unlink/)
- [INFO documentation](https://redis.io/docs/latest/commands/info/)
- [HEXPIRE documentation](https://redis.io/docs/latest/commands/hexpire/)
- [Keys, values and expiration semantics](https://redis.io/docs/latest/develop/using-commands/keyspace/)
- [redis-py connection configuration](https://redis.io/docs/latest/develop/clients/redis-py/connect/)
- [redis-py pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)
- [Redis eviction behavior](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Multi-key operations and SCAN scope](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Active-Active application expiration behavior](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [redis-py connection API and TLS options](https://redis.readthedocs.io/en/stable/connections.html)

**Validation boundary:** reviewed concepts, examples, safe operations and official documentation; offline Python tests do not establish real redis-py, TLS, proxy, ACL, engine timing or actual lab behavior. Live acceptance remains pending.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 12 --- Cache-Aside Pattern](12-cache-aside-pattern.md)**

Chapter 12 will cover:

-   cache-aside architecture
-   read path
-   miss path
-   source fallback
-   cache population
-   write/update path
-   race conditions
-   stale-cache behavior
-   TTL integration
-   source protection
-   retry behavior
-   Python implementation
-   failure injection
-   cache hit/miss observability
-   production cache-aside runbooks
