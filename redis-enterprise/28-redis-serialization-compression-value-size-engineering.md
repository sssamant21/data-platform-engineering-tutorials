# Chapter 28 — Redis Serialization, Compression & Value-Size Engineering

[← Previous · 27](27-redis-pipelining-batching-high-throughput-command-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 29 →](29-redis-key-naming-namespaces-keyspace-design.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Data Representation Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** JSON serialization, compact encodings, schema/version
envelopes, value-size measurement, compression thresholds, CPU/network
tradeoffs, large-value detection, compatibility migration,
corruption/failure injection, observability, troubleshooting, runbooks,
and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis is fast, but application data representation can dominate memory,
network, and client CPU.

A cache entry is not only:

``` text
key -> object
```

It is closer to:

``` text
application object
 -> serialize
 -> optional compress
 -> network
 -> Redis memory
 -> network
 -> optional decompress
 -> deserialize
 -> application object
```

By the end, you should be able to:

-   Explain serialization overhead.
-   Measure encoded value size.
-   Compare JSON formatting and compression, and assess binary alternatives.
-   Design versioned cache payloads.
-   Prevent incompatible readers/writers.
-   Decide when compression is useful.
-   Select compression thresholds from measurements.
-   Understand CPU vs. network/memory tradeoffs.
-   Detect big values.
-   Avoid pathological nested payloads.
-   Design safe migrations between formats.
-   Handle corrupt or unknown payloads.
-   Observe serialization and compression costs.
-   Inject representation failures.
-   Troubleshoot production incidents.
-   Build runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Choose the representation against a measured workload. Record the serialized byte length, framed value length, Redis allocation, network traffic, client CPU and end-to-end latency separately. Compression can lower network traffic while raising decode latency on the busiest read path.

The examples use binary-safe Redis strings containing application JSON. Redis sees the encoded bytes. Parsing, schema validation and compression run in the application. Redis hashes provide a different access model for independent fields.

------------------------------------------------------------------------

# Part 1 --- Serialization

## 3. What Serialization Does

Serialization converts an in-memory object into bytes that can be stored
or transported.

Examples:

``` text
JSON
MessagePack
Protocol Buffers
Avro
custom binary format
plain strings
```

The application owns the compatibility contract.

------------------------------------------------------------------------

# Part 2 --- JSON

## 4. Strengths

JSON is popular because it is:

``` text
human-readable
widely supported
easy to inspect
easy to debug
schema-flexible
```

------------------------------------------------------------------------

## 5. Costs

JSON can add overhead through:

``` text
field names repeated in every object
text representation
escaping
serialization CPU
deserialization CPU
```

Large nested JSON values can become expensive Redis objects.

------------------------------------------------------------------------

# Part 3 --- Compact/Binary Formats

## 6. Potential Benefits

Compare the same logical record and verify round trips before timing. A compact binary format may eliminate repeated field names or reduce numeric overhead. Include schema distribution, unknown fields, integer ranges, timestamps and language bindings in compatibility tests. The lab compares JSON formatting and compression. A binary serialization comparison requires its own representative fixtures.

------------------------------------------------------------------------

# Part 4 --- Schema Version

## 7. Payload Contract

A schema version identifies the structure and meaning of fields. For this lab the decoded document has exactly these four fields.

```json
{"schema_version":1,"customer_id":1001,"status":"active","note":"café"}
```

The reader rejects unknown fields under version 1. Adding a field requires a compatible reader rollout or a new version. Keep a separate source revision for freshness decisions. Schema version 3 can still contain older business data than a version 2 entry.

------------------------------------------------------------------------

# Part 5 --- Codec Version

## 8. Separate Concerns

It can be useful to distinguish:

``` text
business schema version
encoding/codec version
compression algorithm
```

Example metadata:

``` text
schema=v3
codec=json
compression=gzip
```

Do not make readers guess.

------------------------------------------------------------------------

# Part 6 --- Key Versioning

## 9. Alternative Migration Pattern

Instead of changing the value under the same key:

``` text
customer:1001
```

use:

``` text
customer:v2:1001
customer:v3:1001
```

This can simplify staged migration.

Tradeoff:

``` text
temporary duplicate memory
```

------------------------------------------------------------------------

# Part 7 --- Dual Read

## 10. Migration

Read v3 first. Only an actual miss is eligible for the normal v2 fallback. Treat unsupported data, malformed data, permission failures and timeouts as distinct outcomes. Validate identity, source revision, deletion status and freshness before accepting v2. When these cannot be established, use an approved bounded source read or return unavailable.

Coalesce concurrent refreshes for the same resource. Limit fallback QPS, conversion concurrency and write-back bytes. Include fallback latency in the request budget.

------------------------------------------------------------------------

# Part 8 --- Dual Write

## 11. Caution

Dual writes can fail independently. Update or invalidate both namespaces for changes and deletions. Monitor lag and disagreement by source revision. A fallback reader must never overwrite a newer value or resurrect a deleted record. Use a source revision guard with the mutation at the authority, or skip opportunistic write-back.

Retain old readers during rollback testing. Budget peak memory for both populations plus headroom and set a retirement date for the old representation.

------------------------------------------------------------------------

# Part 9 --- Value Size

## 12. Application Bytes

Measure the length of the final UTF-8 byte sequence. For example, `len("é")` is one code point and `len("é".encode("utf-8"))` is two bytes. Whitespace, escaping and the codec header also contribute. In §47 compare len(raw) with len(value) after framing. Neither includes Redis protocol framing.

------------------------------------------------------------------------

# Part 10 --- Redis Memory Usage

## 13. `MEMORY USAGE`

For a known string key, STRLEN reports stored bytes and returns zero for both an absent key and an empty string. MEMORY USAGE estimates the allocation attributable to a key and its value, including overhead. A missing key returns nil. Support depends on the endpoint and permissions.

For nested values the default sample count is five. SAMPLES 0 examines all nested values and can be expensive. Prefer bounded samples of known keys. Do not equate the sum of key estimates with process RSS or provisioned capacity.

------------------------------------------------------------------------

# Part 11 --- Big Values

## 14. Why They Matter

Large values increase:

``` text
network transfer
client memory
serialization time
deserialization time
Redis memory
pipeline response size
replication/persistence traffic
```

They can also amplify hot-key problems.

------------------------------------------------------------------------

# Part 12 --- Full-Object Reads

## 15. Cost

If an application stores a 2 MB serialized object but needs one tiny
field, every read may transfer and decode the entire value.

Consider whether the data model should support more selective access.

------------------------------------------------------------------------

# Part 13 --- Redis Hashes

## 16. Partial Fields

Model frequently accessed fields in a Redis hash when independent reads justify the extra structure. HGET of status can transfer six bytes for the value active. Compare that with fetching and decoding the complete document. A nil HGET result can mean either a missing field or missing key. Define update consistency and expiry for the object before splitting it.

------------------------------------------------------------------------

# Part 14 --- Fragmentation of Application Objects

## 17. Avoid Overcorrection

Splitting one logical object into hundreds of tiny Redis keys can
create:

``` text
more metadata
more commands
more network round trips
more consistency work
```

Balance selective access against key/command overhead.

------------------------------------------------------------------------

# Part 15 --- Compression

## 18. Goal

Compression trades CPU for fewer bytes.

Potential benefits:

``` text
lower Redis memory
lower network transfer
lower replication/persistence bytes
```

Costs:

``` text
compression CPU
decompression CPU
latency
implementation complexity
```

------------------------------------------------------------------------

# Part 16 --- Compression Threshold

## 19. Do Not Compress Everything

Use two gates. First, skip compression below a measured size. Second, keep the compressed representation only when its complete stored size saves enough bytes. The example tries gzip at 1,024 raw bytes and requires at least 10% savings including the three-byte marker. These are illustrative choices. A failed attempt still consumed CPU.

------------------------------------------------------------------------

# Part 17 --- Compression Ratio

## 20. Formula

Define the retained fraction as compressed bytes divided by original bytes. For 25 KiB from 100 KiB the fraction is 0.25, the savings are 75% and the original-to-compressed ratio is 4:1. Report which convention you use. Skip division for an empty input.

Compare framed bytes when deciding what to store. For a dataset calculate total stored bytes divided by total baseline bytes. An unweighted mean of per-record fractions gives tiny and large records equal influence.

------------------------------------------------------------------------

# Part 18 --- Compressibility

## 21. Data Matters

Highly repetitive text often compresses well.

Already compressed/encrypted data may compress poorly.

Examples often poor:

``` text
JPEG
PNG
ZIP
encrypted blobs
many binary media formats
```

Avoid wasting CPU trying to recompress incompressible data.

------------------------------------------------------------------------

# Part 19 --- CPU vs. Network

## 22. Tradeoff

Compression may help when:

``` text
network is expensive
values are large
data compresses well
CPU has headroom
```

It may hurt when:

``` text
values are small
CPU is saturated
latency is extremely sensitive
data compresses poorly
```

------------------------------------------------------------------------

# Part 20 --- Compression Algorithm

## 23. Selection

Algorithms differ in:

``` text
compression ratio
compression speed
decompression speed
library support
compatibility
```

Choose from workload measurements and organizational standards.

Do not introduce a codec that operational tooling cannot support.

------------------------------------------------------------------------

# Part 21 --- Header / Envelope

## 24. Self-Describing Payload

The lab reserves three prefix bytes. J1: means UTF-8 JSON using envelope version 1. G1: means a single gzip member containing the same JSON. The inner schema_version is independent. These are local application conventions. The zlib benchmark produces a different wrapper and has no accepted storage marker here.

A recognized prefix identifies a decoding path. It cannot authenticate a writer. Restrict writers and verify the expected business identity after decoding.

------------------------------------------------------------------------

# Part 22 --- Corruption

## 25. Invalid Payload

Separate malformed data from an unsupported codec or schema. Emit a bounded reason code and reader version. Avoid payloads, raw keys, IDs and full parser errors in telemetry. Prevent a corrupt hot key from triggering a source request per reader. Bound fallback and alert on rising failure rates.

------------------------------------------------------------------------

# Part 23 --- Cache vs. Source of Truth

## 26. Recovery

For a derived cache, replace only after verifying that the examined entry is still current. A delayed unconditional delete can remove another worker's repair. Prefer a guarded refresh or expiry. For authoritative Redis data preserve evidence under access controls and use the approved recovery procedure.

------------------------------------------------------------------------

# Part 24 --- Deserialization Safety

## 27. Untrusted Formats

Avoid executable object deserializers for untrusted data. Limit stored bytes before accepting a value and cap decompressed output independently. A length check after an unrestricted GET cannot recover bandwidth or memory already spent. For a bounded string read use GETRANGE from zero through the limit inclusively to obtain at most one extra byte for overflow detection.

A JSON byte cap alone cannot bound object allocations, parser depth or CPU precisely. For untrusted inputs apply structural and resource limits before materializing arbitrary nested data. The flat-schema lab checks shape after parsing and catches recursion errors. It is a teaching example for controlled writers.

------------------------------------------------------------------------

# Part 25 --- Validation

## 28. After Decode

Reject duplicate JSON names, malformed UTF-8, nonfinite numbers and unexpected types. In Python, true decoded as True can compare equal to 1. Require an exact integer type for numeric identifiers and versions. Compare the decoded identifier with the requested record and enforce tenant scope separately. Limit byte lengths after encoding.

------------------------------------------------------------------------

# Part 26 --- Null / Missing Semantics

## 29. Define Them

| Observation | Interpretation |
|---|---|
| GET returns nil | Missing key |
| Explicit supported null envelope | Cached null if the contract permits it |
| Verified negative marker | Authoritative absence for the marker lifetime |
| Invalid bytes or fields | Corrupt or incompatible data |
| Unrecognized version | Reader compatibility problem |
| Request error | Availability or access failure |

GETRANGE returns empty bytes for a missing key or an empty range. Never infer a definite miss from that alone. The optional lab expects a confirmed nonempty fixture and treats any mismatch as inconclusive.

------------------------------------------------------------------------

# Part 27 --- Negative Cache Payload

## 30. Explicit Marker

A separate negative-cache contract could use `{"schema_version":1,"state":"NOT_FOUND"}` with a short TTL. The positive-record decoder in §47 intentionally rejects this shape. Use a separate namespace or tagged union and invalidate the marker when the record is created. Never cache a source timeout as absence.

------------------------------------------------------------------------

# Part 28 --- Encryption

## 31. Compression Ordering

Where approved, compress before encryption. Avoid compressing secrets together with attacker-controlled input when output length can be observed. Keep verified transport encryption enabled and follow the data classification policy. Compression does not provide confidentiality.

------------------------------------------------------------------------

# Part 29 --- Pipelining Interaction

## 32. Chapter 27 Connection

Budget for both the encoded batch and its decoded working set. Sixteen 2 KiB values that each expand to 32 KiB can produce 512 KiB of JSON before object allocation. Include concurrent batches and retained results. Apply [Chapter 27's batch limits](27-redis-pipelining-batching-high-throughput-command-engineering.md) and bound decode concurrency.

------------------------------------------------------------------------

# Part 30 --- Hot-Key Interaction

## 33. Chapter 18 Connection

A 1 MB value requested 5,000 times/sec is not merely a key-frequency
problem.

Approximate payload transfer:

``` text
1 MB × 5,000/sec
≈ 5 GB/sec
```

before protocol/transport effects.

Value size and popularity must be analyzed together.

------------------------------------------------------------------------

# Part 31 --- Cache Warming

## 34. Chapter 16 Connection

Warming thousands of large serialized values can consume:

``` text
source bandwidth
client CPU
Redis network
Redis memory
```

Bound warming concurrency and bytes/sec.

------------------------------------------------------------------------

# Part 32 --- Memory Pressure

## 35. Chapter 17 Connection

Large values reduce the number of entries that fit in memory and can
accelerate eviction.

Track both:

``` text
key count
bytes
```

------------------------------------------------------------------------

# Part 33 --- Observability

## 36. Size Metrics

Track distributions such as:

``` text
serialized_value_bytes
compressed_value_bytes
```

Prefer histograms/distributions rather than raw-key labels.

------------------------------------------------------------------------

## 37. Codec Latency

Track:

``` text
serialization_duration
deserialization_duration
compression_duration
decompression_duration
```

------------------------------------------------------------------------

## 38. Failure Metrics

Track:

``` text
decode_errors_total
unsupported_schema_total
compression_errors_total
decompression_errors_total
migration_fallback_total
```

------------------------------------------------------------------------

## 39. Ratio Metrics

Useful:

``` text
compression_ratio
compressed_fraction
large_value_fraction
```

------------------------------------------------------------------------

# Part 34 --- SLO Impact

## 40. End-to-End Latency

Cache latency should be decomposed:

``` text
pool wait
Redis/network
decompression
deserialization
application validation
```

A fast Redis command can still produce a slow cache read.

------------------------------------------------------------------------

# Part 35 --- Capacity Model

## 41. Memory

Stratify by value family, size and representation. Multiply the count in each group by its mean measured key allocation and sum the results. For example, 100,000 entries averaging 2,048 bytes require about 195.3 MiB in key allocations. Add allowances for replication, migration overlap, fragmentation, buffers, growth and operational headroom according to the deployment.

------------------------------------------------------------------------

## 42. Network

Estimate read requests, read replies, write requests and acknowledgements separately. Weight by access frequency. Saving 1,000 reply bytes on each of 5,000 reads/s removes about 5 MB/s of application payload. Measure protocol, TLS, replication and persistence costs independently.

------------------------------------------------------------------------

## 43. Client CPU

Estimate CPU demand from measured CPU seconds per operation multiplied by operations per second. At 5,000 decodes/s and 80 microseconds of CPU per decode, decoding alone consumes about 0.4 CPU core on average. Wall-clock samples in §47 include scheduling effects. Profile process CPU under representative concurrency before sizing.

------------------------------------------------------------------------

# Part 36 --- Hands-On Lab

## 44. Objectives

Run the codec benchmark and rejection checks offline. Then use the optional Redis exercise to compare stored bytes, key allocation and a single hash field. Treat migration, load and failure scenarios as separate tests. Record which results were measured, simulated or deferred.

------------------------------------------------------------------------

## 45. Prerequisites

The offline files require Python 3.9 or newer with assertions enabled. They use only the standard library. Record the Python and zlib versions. The examples use reproducible synthetic data and contain no customer records.

------------------------------------------------------------------------

# Part 37 --- Environment

## 46. Variables

The offline lab needs no Redis configuration. For §54 use the [Chapter 11 connection helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Confirm a disposable single-writer database, certificate-matching hostname, CA, scoped ACL, interactive password, binary replies, finite socket timeouts and disabled retries.

Verify support for the connection checks, SET, GETRANGE, MEMORY USAGE, PTTL, EVAL, EXISTS, HSET, PEXPIRE and HGET. Restrict keys to the lab namespace. Skip live work if the endpoint or permissions are unsuitable. A failed expiry after hash creation can leave a persistent key. Check permissions before the run.

------------------------------------------------------------------------

# Part 38 --- Main Lab

## 47. Create `chapter28_value_engineering_lab.py`

The encoder accepts a flat, bounded schema. The reader accepts only two explicit markers and checks identity. The benchmark uses level 6 for both compression wrappers.

```python
import gzip
import json
import zlib
from math import ceil
from random import Random
from time import perf_counter_ns

RAW = 32768
STORED = 16384
THRESHOLD = 1024
PLAIN, GZIP = b"J1:", b"G1:"


class Unsupported(ValueError):
    pass


def invalid(*_):
    raise ValueError("invalid payload")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            invalid()
        result[key] = value
    return result


def validate(obj):
    if type(obj) is not dict or type(obj.get("schema_version")) is not int:
        invalid()
    if obj["schema_version"] != 1:
        raise Unsupported("schema")
    if obj.keys() != {"schema_version", "customer_id", "status", "note"}:
        invalid()
    ident, status, note = obj["customer_id"], obj["status"], obj["note"]
    if type(ident) is not int or not 1 <= ident <= 999999:
        invalid()
    if status not in ("active", "inactive"):
        invalid()
    if type(note) is not str or len(note) > RAW or len(note.encode("utf-8")) > RAW:
        invalid()
    return obj


def compact(obj):
    raw = json.dumps(validate(obj), separators=(",", ":"), ensure_ascii=False,
                     allow_nan=False).encode("utf-8")
    if len(raw) > RAW:
        invalid()
    return raw


def pack(raw):
    return gzip.compress(raw, compresslevel=6, mtime=0)


def encode(obj):
    raw = compact(obj)
    value = PLAIN + raw
    if len(raw) >= THRESHOLD:
        candidate = GZIP + pack(raw)
        if len(candidate) * 10 <= len(value) * 9:
            value = candidate
    if len(value) > STORED:
        invalid()
    return value


def inflate(data, wbits=31):
    stream = zlib.decompressobj(wbits)
    try:
        raw = stream.decompress(data, RAW + 1)
    except zlib.error:
        raise ValueError("corrupt stream") from None
    if len(raw) > RAW or not stream.eof or stream.unused_data or stream.unconsumed_tail:
        invalid()
    return raw


def parse(raw):
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_constant=invalid, parse_float=invalid)
        return validate(obj)
    except Unsupported:
        raise
    except (ValueError, RecursionError):
        raise ValueError("invalid JSON or fields") from None


def decode(value, expected_id):
    if type(value) is not bytes or not 3 <= len(value) <= STORED:
        invalid()
    tag, body = value[:3], value[3:]
    if tag == GZIP:
        body = inflate(body)
    elif tag != PLAIN:
        raise Unsupported("codec")
    obj = parse(body)
    if type(expected_id) is not int or obj["customer_id"] != expected_id:
        invalid()
    return obj


def record(note):
    return dict(schema_version=1, customer_id=1001, status="active", note=note)


def p95_us(fn):
    fn()
    times = []
    for _ in range(100):
        start = perf_counter_ns()
        fn()
        times.append(perf_counter_ns() - start)
    return sorted(times)[ceil(0.95 * len(times)) - 1] / 1000


def run():
    rng = Random(28)
    print("kind pretty raw gzip zlib stored tag gzip/raw")
    for n in (32, 1024, 8192):
        for kind, note in (("repeat", "é" * n), ("hex", rng.randbytes(n).hex())):
            obj = record(note)
            pretty = json.dumps(obj, indent=2, ensure_ascii=False).encode()
            raw = compact(obj)
            gz, zl, value = pack(raw), zlib.compress(raw, 6), encode(obj)
            if decode(value, 1001) != obj or inflate(gz) != raw or inflate(zl, 15) != raw:
                raise RuntimeError("round trip failed")
            print(kind, len(pretty), len(raw), len(gz), len(zl), len(value),
                  value[:3], round(len(gz) / len(raw), 3))
            print("p95 us", {name: p95_us(fn) for name, fn in (
                ("serialize", lambda: compact(obj)), ("parse", lambda: parse(raw)),
                ("gzip", lambda: pack(raw)), ("gunzip", lambda: inflate(gz)),
                ("zlib", lambda: zlib.compress(raw, 6)), ("unzlib", lambda: inflate(zl, 15)),
                ("encode", lambda: encode(obj)), ("decode", lambda: decode(value, 1001)))})


if __name__ == "__main__":
    run()
```

------------------------------------------------------------------------

# Part 39 --- Run Lab

## 48. Execute

Run `python chapter28_value_engineering_lab.py`. Expect six size rows, each followed by timing data. Each timing includes one discarded warm-up and 100 measured calls. The nearest-rank p95 is the 95th sorted observation. Serialization and parsing include field validation. End-to-end encode and decode include the selected codec path. Do not add overlapping measurements.

Example from an offline Python 3.12.16 run with the same raw length in both rows follows. Exact compressed sizes can vary by runtime.

| Note | Compact bytes | gzip bytes | zlib bytes | Stored bytes including G1: |
|---|---:|---:|---:|---:|
| Repeated Unicode | 2,115 | 97 | 85 | 100 |
| Seeded hexadecimal text | 2,115 | 1,241 | 1,229 | 1,244 |

Both rows pass the savings gate. The different results at equal size show why the content mix matters. Redis allocation and network performance require separate measurements.

------------------------------------------------------------------------

# Part 40 --- Compression Threshold Lab

## 49. Test Multiple Sizes

The two note generators produce equal UTF-8 lengths for each n. Hex encoding introduces redundancy, so the seeded text is still compressible. Add representative sanitized fixtures to an approved performance study. Keep oversize tests separate from the storage contract. Do not raise the decoder limits merely to fit large inputs.

------------------------------------------------------------------------

# Part 41 --- Threshold Function

## 50. Example

The stored cap is 16 KiB including the marker. The raw JSON cap is 32 KiB. Input larger than the raw cap is rejected even if it would compress well. A candidate above the stored cap after the policy decision is rejected. A service may bypass derived caching for such a record under its documented fallback policy.

------------------------------------------------------------------------

# Part 42 --- Decoder

## 51. Example

Call decode(value, expected_id) only after handling the Redis result. It checks stored size, selects a decoder, parses UTF-8 JSON, validates fields and verifies identity. The inflate helper uses a gzip wrapper with wbits 31 and requests at most RAW + 1 bytes. It rejects overflow, an unfinished stream, unconsumed input and trailing data including a second member. No unbounded flush is needed. The zlib benchmark uses wbits 15 separately.

------------------------------------------------------------------------

# Part 43 --- Corruption Lab

## 52. Invalid Compressed Payload

Save as `check28.py` beside §47 and run `python check28.py`. Expect “Codec and schema checks passed”.

```python
from chapter28_value_engineering_lab import (
    RAW, STORED, THRESHOLD, GZIP, PLAIN, Unsupported, compact, decode,
    encode, pack, record,
)


def reject(value, error=ValueError):
    try:
        decode(value, 1001)
    except ValueError as exc:
        if type(exc) is error:
            return
    raise AssertionError("wrong failure category")


small = record("café")
large = record("abc" * 3000)
for obj, marker in ((small, PLAIN), (large, GZIP)):
    stored = encode(obj)
    assert stored.startswith(marker) and decode(stored, 1001) == obj

base = len(compact(record("")))
for n in (THRESHOLD - 1, THRESHOLD, RAW):
    obj = record("a" * (n - base))
    assert len(compact(obj)) == n
    assert encode(obj)[:3] == (PLAIN if n < THRESHOLD else GZIP)
    assert decode(encode(obj), 1001) == obj

gz = encode(large)
for value in (None, b"", b"J1:\xff", b"J1:null", b"J1:[]", b"G1:bad",
              gz[:-1], gz + b"x", gz + gz[3:], PLAIN + b"x" * STORED,
              GZIP + pack(b"x" * (RAW + 1)), b'J1:{"schema_version":true}',
              PLAIN + compact(small).replace(b"1001", b"1002"),
              PLAIN + compact(small).replace(b"{", b'{"status":"active",')):
    reject(value)
reject(b"X1:{}", Unsupported)
reject(b'J1:{"schema_version":999}', Unsupported)
print("Codec and schema checks passed")
```

------------------------------------------------------------------------

# Part 44 --- Unsupported Version Lab

## 53. Test

The last two tests require the Unsupported exception for an unknown marker and an unsupported schema. The boolean schema example must fail as malformed. Count the two failure classes separately. Never delete a newer writer's payload merely because an older reader cannot understand it.

------------------------------------------------------------------------

# Part 45 --- Hash Access Lab

## 54. Partial Read

Save as `live28.py`. Run `python live28.py` only after §46. Equal-length suffixes reduce key-length bias. Both string encodings must decode to the same object. The hash contains only status and note, so compare its field transfer separately from whole-record storage.

```python
from secrets import token_hex
from chapter28_value_engineering_lab import (
    GZIP, PLAIN, STORED, compact, decode, pack, record,
)

HASH = """
if redis.call('EXISTS', KEYS[1]) ~= 0 then return 0 end
redis.call('HSET', KEYS[1], 'status', 'active', 'note', ARGV[1])
return redis.call('PEXPIRE', KEYS[1], 60000)
"""


def measure(client):
    run = "tutorial:chapter28:" + token_hex(16) + ":"
    print("Synthetic prefix", run)
    obj = record("é" * 1024)
    raw = compact(obj)
    for suffix, value in (("j", PLAIN + raw), ("g", GZIP + pack(raw))):
        key = run + suffix
        if client.set(key, value, nx=True, ex=60) is not True:
            raise RuntimeError("collision or unconfirmed create")
        data = client.getrange(key, 0, STORED)
        if data != value or decode(data, 1001) != obj:
            raise RuntimeError("read mismatch")
        used = client.memory_usage(key)
        if type(used) is not int or used <= 0 or client.pttl(key) <= 0:
            raise RuntimeError("invalid measurement")
        print(suffix, "value bytes", len(data), "key allocation", used)
    key = run + "h"
    if client.eval(HASH, 1, key, obj["note"].encode()) != 1:
        raise RuntimeError("hash setup failed")
    status = client.hget(key, "status")
    if status != b"active" or client.pttl(key) <= 0:
        raise RuntimeError("hash check failed")
    print("status payload bytes", len(status))


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CODEC LAB")
    try:
        measure(client)
    except Exception:
        raise SystemExit("Inconclusive. Stop and check exact run keys.") from None
    finally:
        client.close()
```

Expect 2,118 plain framed bytes and six status bytes. Compare the measured compressed length and allocation on your deployment. HGET payload size excludes framing and request bytes. The script serializes hash creation and expiry. A runtime error can leave earlier writes applied.

------------------------------------------------------------------------

# Part 46 --- Migration Lab

## 55. v2 to v3

This is a design exercise. The executable reader supports business schema 1 only. Model v2 at source revision 41 with ten seconds of freshness remaining. If conversion takes two seconds, v3 can inherit at most eight seconds, further limited by its own policy. Never grant a fresh full TTL on fallback. Reject expired, persistent or unverifiable entries under this policy.

Now let revision 42 or a deletion arrive during conversion. Require the authoritative revision check to prevent publishing 41. NX alone cannot detect a deletion when the key is absent. If no safe guard exists, skip write-back. Canary the new path, cap conversion traffic, measure version disagreement and verify rollback before retiring v2.

------------------------------------------------------------------------

# Part 47 --- Failure Injection

## 56. Failure 1 --- Oversized JSON

Use local fixtures for §§56–65. Encoding record("a" * RAW) must fail because the JSON fields and syntax also consume bytes. Compare with the exact RAW boundary in §52.

------------------------------------------------------------------------

## 57. Failure 2 --- Compress Tiny Values

Compare the first two small rows from §48. Even if gzip saves bytes on one tiny example, both use J1: under this policy. Record the CPU spent on a diagnostic compression attempt separately.

------------------------------------------------------------------------

## 58. Failure 3 --- Incompressible Data

Compare `len(pack(Random(28).randbytes(8192)))` with 8,192. In the example environment gzip produced 8,215 bytes. This binary experiment exercises the compressor alone. Arbitrary binary input is outside the JSON contract.

------------------------------------------------------------------------

## 59. Failure 4 --- Corrupt Payload

Use the truncated, trailing-data and duplicate-member samples in §52. Verify bounded rejection. Model a single coalesced fallback and emit a reason code without logging the payload.

------------------------------------------------------------------------

## 60. Failure 5 --- Unknown Schema

Use the schema 999 fixture. Require an unsupported-version outcome with no write or deletion.

------------------------------------------------------------------------

## 61. Failure 6 --- Mixed Writers

Simulate one writer producing v1 while another writes v2 to the same
unversioned key.

Observe compatibility risk.

Use versioned envelope/key migration.

------------------------------------------------------------------------

## 62. Failure 7 --- Large Pipeline Responses

Model the sixteen-value expansion in §32. Double the number of simultaneous batches and confirm that decoded JSON alone can reach 1 MiB. Add the cost of retained objects before setting a concurrency cap.

------------------------------------------------------------------------

## 63. Failure 8 --- Hot Big Value

Use the byte-rate calculation in §33. Compare a six-byte status reply with a full 1 MB document at the same request rate. Include the cost of maintaining the hash separately.

------------------------------------------------------------------------

## 64. Failure 9 --- Compression CPU Saturation

Using §43, double per-decode CPU from 80 to 160 microseconds at 5,000 reads/s. The modeled cost rises to 0.8 core. Confirm actual saturation and tail latency only with an approved load test.

------------------------------------------------------------------------

## 65. Failure 10 --- Migration Storm

Model 100 concurrent misses on the same v3 key. Independent fallback can add 100 v2 reads and conversions. A shared in-flight refresh can coalesce them while it runs. Test different keys separately and cap aggregate concurrency. Track rejected work, conversion failures and stale-write prevention.

------------------------------------------------------------------------

# Part 48 --- Troubleshooting

## 66. Redis Memory Higher Than Expected

Check:

``` text
raw payload size
MEMORY USAGE
key length
object representation
allocator overhead
duplicate versions
compression policy
```

------------------------------------------------------------------------

## 67. Network High

Check:

``` text
value-size distribution
hot keys
read QPS
pipeline response bytes
compression coverage
```

------------------------------------------------------------------------

## 68. Application CPU High

Check:

``` text
JSON encode/decode
compression/decompression
object allocation
large nested values
request concurrency
```

------------------------------------------------------------------------

## 69. Cache Read Slow but Redis Fast

Break down:

``` text
Redis/network
decompression
deserialization
validation
```

The bottleneck may be outside Redis execution.

------------------------------------------------------------------------

## 70. Decode Errors After Deployment

Check:

``` text
writer version
reader version
schema version
codec marker
compression marker
deployment order
```

Stop incompatible writers if necessary.

------------------------------------------------------------------------

## 71. Memory Doubled During Migration

Check whether both:

``` text
v2
v3
```

keys coexist.

Confirm TTL and retirement plan for old versions.

------------------------------------------------------------------------

## 72. Compression Does Not Save Memory

Check:

``` text
payload size
compressibility
Redis MEMORY USAGE
framing overhead
algorithm
```

Raw byte reduction may not map one-to-one to allocator memory reduction
for small values.

------------------------------------------------------------------------

## 73. Large-Value P99

Check:

``` text
value bytes
network
client decode CPU
pipeline size
hotness
pool wait
```

------------------------------------------------------------------------

# Part 49 --- Production Runbooks

## 74. Runbook --- Big-Value Incident

``` text
1. Identify affected key pattern.
2. Measure value bytes.
3. Measure MEMORY USAGE samples.
4. Measure read/write rate.
5. Check hot-key concentration.
6. Check network.
7. Check client decode CPU.
8. Reduce payload/model safely.
9. Validate compatibility.
10. Confirm P99 and memory recover.
```

------------------------------------------------------------------------

## 75. Runbook --- Decode Failure Spike

``` text
1. Identify reader/writer versions.
2. Capture codec/schema metadata.
3. Classify malformed vs. unsupported.
4. Stop incompatible writes if needed.
5. Preserve source-of-truth safety.
6. Invalidate derived corrupt cache only if safe.
7. Rebuild using supported format.
8. Monitor fallback traffic.
9. Verify error rate clears.
10. Add compatibility test.
```

------------------------------------------------------------------------

## 76. Runbook --- Compression CPU Regression

``` text
1. Measure compression/decompression CPU.
2. Measure value-size distribution.
3. Measure compression ratio.
4. Check threshold.
5. Check algorithm/settings.
6. Compare network savings.
7. Raise threshold or change policy if justified.
8. Load-test.
9. Verify latency.
10. Document selected tradeoff.
```

------------------------------------------------------------------------

## 77. Runbook --- Schema Migration

``` text
1. Define old/new schema.
2. Define reader compatibility.
3. Deploy compatible readers first.
4. Introduce versioned writes.
5. Monitor fallback.
6. Bound conversion/write-back.
7. Pre-warm if needed.
8. Retire old writes.
9. Expire/remove old cache safely.
10. Remove fallback after validation.
```

------------------------------------------------------------------------

## 78. Runbook --- Network Saturation From Values

``` text
1. Measure Redis network.
2. Measure value-size distribution.
3. Identify hot patterns.
4. Measure QPS.
5. Check pipeline response size.
6. Evaluate compression.
7. Evaluate selective field access.
8. Protect Redis/client capacity.
9. Load-test redesign.
10. Confirm network headroom.
```

------------------------------------------------------------------------

# Part 50 --- Value Design Template

## 79. Fields

``` text
Key pattern:
Data owner:
Redis role:
Serialization format:
Schema version:
Codec version:
Compression:
Compression threshold and minimum savings:
Stored and decoded byte caps:
Average raw bytes:
P95 raw bytes:
P99 raw bytes:
Average Redis MEMORY USAGE:
Read QPS:
Write QPS:
Hot-key risk:
Partial-field access needed:
TTL:
Migration strategy:
Unknown-version behavior:
Decode-failure behavior:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 51 --- Compression Benchmark Template

## 80. Record

Use one row per size, data family, codec and version. Record sample count, compression level, host CPU and concurrency. Use a shared baseline when calculating savings.

| Family | Raw bytes | Framed bytes | Stored/raw | Encode p95 µs | Decode p95 µs | Redis allocation |
|---|---:|---:|---:|---:|---:|---:|
| Repeated Unicode | 2,115 | 100 | 0.047 | Measure locally | Measure locally | Pending |
| Hex text | 2,115 | 1,244 | 0.588 | Measure locally | Measure locally | Pending |

These illustrative fractions include the marker. The printed gzip/raw column excludes it. The optional live exercise measures only the repeated Unicode fixture.

------------------------------------------------------------------------

# Part 52 --- Decision Guide

## 81. Keep Plain JSON When

``` text
payloads are reasonably small
human inspection is valuable
CPU/latency is acceptable
memory/network headroom exists
compatibility simplicity matters
```

------------------------------------------------------------------------

## 82. Consider Compact/Binary Encoding When

``` text
payload volume is large
network/memory cost matters
schema/tooling is mature
measured benefit is meaningful
```

------------------------------------------------------------------------

## 83. Consider Compression When

``` text
payload exceeds measured threshold
compression ratio is useful
CPU has headroom
network/memory savings matter
```

------------------------------------------------------------------------

## 84. Avoid Compression When

``` text
payload is tiny
data is already compressed/encrypted
ratio is poor
CPU/latency cost exceeds savings
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 85. Value Engineering

-   [ ] Serialization format documented.
-   [ ] Schema version documented.
-   [ ] Codec/compression marker documented.
-   [ ] Average/P95/P99 value sizes measured.
-   [ ] Redis `MEMORY USAGE` sampled.
-   [ ] Big-value threshold defined operationally.
-   [ ] Serialization latency measured.
-   [ ] Deserialization latency measured.
-   [ ] Compression ratio measured.
-   [ ] Compression latency measured.
-   [ ] Decompression latency measured.
-   [ ] Compression threshold benchmarked.
-   [ ] Incompressible payload behavior tested.
-   [ ] Unknown schema behavior tested.
-   [ ] Corrupt payload behavior tested.
-   [ ] Cache-miss vs. decode-failure semantics separated.
-   [ ] Partial-field access reviewed.
-   [ ] Pipeline response impact reviewed.
-   [ ] Hot-big-key risk reviewed.
-   [ ] Migration strategy tested.
-   [ ] Mixed-version deployment tested.
-   [ ] Migration traffic bounded.
-   [ ] Observability available.
-   [ ] Oversize, identity mismatch and malformed-stream handling tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 86. Questions

You should be able to answer:

1.  What is serialization?
2.  Why can JSON consume more bytes than compact formats?
3.  Why is JSON still useful operationally?
4.  Why version cached payloads?
5.  What is the difference between schema and codec version?
6.  How can key versioning simplify migration?
7.  What is dual read?
8.  What are the costs of dual write?
9.  Why measure encoded bytes before Redis?
10. What does `MEMORY USAGE` tell you?
11. Why can Redis memory exceed raw payload bytes?
12. Why are big values operationally expensive?
13. When can Redis hashes help selective access?
14. Why not split every field into its own key?
15. What does compression trade?
16. Why use a compression threshold?
17. What is compression ratio?
18. Why are encrypted/compressed formats poor compression candidates?
19. Why should payloads identify their codec?
20. How should a derived cache handle corrupt values?
21. Why is unsafe object deserialization dangerous?
22. Why distinguish cached null from cache miss?
23. How do large values affect pipelines?
24. How do hot keys and value size interact?
25. Why can cache warming of large values be dangerous?
26. Which codec metrics should be monitored?
27. Why can Redis be fast while cache reads remain slow?
28. Why can migration temporarily double memory?
29. Why must mixed-version deployments be tested?
30. What must pass before a value format is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 87. Lab Completion

-   [ ] Serialized representative JSON.
-   [ ] Compared pretty and compact JSON.
-   [ ] Stored encoded values.
-   [ ] Measured `MEMORY USAGE`.
-   [ ] Tested gzip.
-   [ ] Tested zlib.
-   [ ] Calculated compression ratios.
-   [ ] Benchmarked serialization.
-   [ ] Benchmarked deserialization.
-   [ ] Benchmarked compression.
-   [ ] Benchmarked decompression.
-   [ ] Tested multiple payload sizes.
-   [ ] Evaluated compression threshold.
-   [ ] Implemented codec marker.
-   [ ] Implemented schema validation.
-   [ ] Injected corrupt payload.
-   [ ] Injected unknown schema.
-   [ ] Tested hash partial-field access.
-   [ ] Reviewed v2→v3 migration.
-   [ ] Tested ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed value design template.
-   [ ] Completed compression benchmark table.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 88. Lab Cleanup

The offline files do not connect to Redis. The optional live run closes its client and sets a 60-second lifetime on each synthetic key. After the last possible write, wait for expiry and verify PTTL returns -2 on the exact recorded prefix plus each of j, g and h. A value of -1 indicates a persistent key. If an operation timed out or the script failed, stop and reconcile only those keys with the disposable database owner. Do not replay uncertain writes or sweep a namespace.

------------------------------------------------------------------------

# 89. Key Takeaways

1.  Redis performance includes application serialization and
    deserialization cost.
2.  Measure value bytes and Redis memory rather than estimating from
    object shape.
3.  JSON is operationally convenient but may have size and CPU overhead.
4.  Compact/binary formats should be adopted only after measured
    benefit.
5.  Version payload schemas and codecs explicitly.
6.  Versioned keys and dual-read patterns can make migrations safer.
7.  Compression trades CPU and complexity for fewer bytes.
8.  Compress only when measured payload size and compressibility justify
    it.
9.  Large values increase memory, network, pipeline, replication, and
    client costs.
10. Selective data access can be better than repeatedly decoding huge
    whole objects.
11. Do not fragment data into excessive tiny keys without considering
    command/key overhead.
12. Corrupt and unsupported payloads need explicit handling.
13. Derived-cache corruption can often be rebuilt from the source of
    truth; authoritative Redis data requires a different recovery model.
14. Distinguish cache miss, negative cache, decode failure, and
    unsupported schema.
15. Large hot values combine frequency and byte-volume risks.
16. Compression can move the bottleneck from network to client CPU.
17. Schema migrations can temporarily increase Redis memory and traffic.
18. Observability should include bytes, codec latency, failures, and
    compression ratios.
19. Test mixed application versions before production rollout.
20. Production value design is a capacity, compatibility, and
    reliability decision---not merely a serialization-library choice.

------------------------------------------------------------------------

# 90. References

- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [STRLEN](https://redis.io/docs/latest/commands/strlen/)
- [GETRANGE](https://redis.io/docs/latest/commands/getrange/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [HGET](https://redis.io/docs/latest/commands/hget/)
- [HSET](https://redis.io/docs/latest/commands/hset/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [Redis strings](https://redis.io/docs/latest/develop/data-types/strings/)
- [Redis hashes](https://redis.io/docs/latest/develop/data-types/hashes/)
- [Pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Python JSON parsing and encoding](https://docs.python.org/3/library/json.html)
- [Python gzip](https://docs.python.org/3/library/gzip.html)
- [Python zlib stream limits](https://docs.python.org/3/library/zlib.html)
- [Python timing functions](https://docs.python.org/3/library/time.html)
- [RFC 8259 — JSON](https://www.rfc-editor.org/rfc/rfc8259.html)
- [EXISTS](https://redis.io/docs/latest/commands/exists/)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [Redis Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)

Continue to [Chapter 29 — Redis Key Naming, Namespaces & Keyspace Design](29-redis-key-naming-namespaces-keyspace-design.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 29 — Redis Key Naming, Namespaces & Keyspace Design](29-redis-key-naming-namespaces-keyspace-design.md)

Chapter 29 will cover:

-   key naming conventions
-   service namespaces
-   environment isolation
-   tenant identifiers
-   key length tradeoffs
-   versioned keys
-   hash tags
-   cluster slot placement
-   hot-slot prevention
-   TTL ownership
-   discoverability
-   safe `SCAN`
-   operational cleanup
-   migration
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
