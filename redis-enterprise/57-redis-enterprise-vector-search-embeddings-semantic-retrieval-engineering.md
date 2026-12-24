# Chapter 57 — Redis Enterprise Vector Search, Embeddings & Semantic Retrieval Engineering

[← Previous · 56](56-redis-enterprise-search-query-architecture-indexing-operations.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 58 →](58-redis-enterprise-vector-search-performance-capacity-retrieval-quality-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → AI Retrieval / Production Search Engineering\
**Audience:** AI Engineers, Developers, SREs, DBREs, Platform Engineers,
Redis Administrators, Application Architects\
**Lab type:** Vector modeling, embeddings, FLAT/HNSW index design, KNN
retrieval, metadata filtering, hybrid search, ingestion, re-embedding,
memory/capacity, recall/latency benchmarking, RAG integration,
observability, failure injection, troubleshooting, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

Vector Search allows Redis to retrieve objects based on similarity
rather than only exact keys or lexical terms.

A typical architecture is:

``` text
source content
   |
embedding model
   |
vector
   |
Redis document
   |
vector index
   |
query vector
   |
K-nearest-neighbor search
   |
ranked results
```

For AI applications, this often becomes part of a retrieval pipeline:

``` text
user question
   |
embedding model
   |
query vector
   |
authorized filter + Redis KNN search
   |
verify result access
   |
top-K context
   |
LLM
   |
response
```

Production vector search is not only an index command.

You must engineer:

``` text
embedding model compatibility
vector dimensions
data type
distance metric
index algorithm
metadata
memory
recall
latency
ingestion
re-embedding
security
observability
recovery
```

By the end of this chapter, you should be able to:

-   explain vector-search architecture.
-   define embedding contracts.
-   choose vector dimensions and storage types.
-   choose a similarity metric.
-   understand FLAT and HNSW tradeoffs.
-   build vector schemas.
-   ingest vector documents.
-   execute KNN retrieval.
-   combine vector and metadata filters.
-   design hybrid lexical/vector retrieval.
-   measure recall and latency.
-   estimate vector/index memory.
-   manage embedding-model upgrades.
-   plan re-embedding.
-   integrate retrieval with RAG safely.
-   troubleshoot vector-search failures.
-   define production runbooks and acceptance gates.

------------------------------------------------------------------------

# 2. Core Production Principle

Version the document encoder, query encoder, prompts, preprocessing, chunking, normalization, dimension, numeric format and distance metric together. Some models use different instructions for documents and questions. Use the pair the model supports. Equal dimensions alone cannot establish compatibility.

------------------------------------------------------------------------

# Part 1 --- What Is an Embedding?

## 3. Concept

An embedding converts content into a numeric vector.

Example:

``` text
"reset my password"
   |
embedding model
   |
[0.12, -0.44, 0.08, ...]
```

Semantically similar content should generally be represented closer in
the model's vector space.

------------------------------------------------------------------------

# Part 2 --- Vector Dimensions

## 4. Fixed Length

A model may produce vectors with a fixed dimension:

``` text
384
768
1024
1536
3072
...
```

The index definition must match the actual vector dimension.

A dimension mismatch is a correctness/configuration error.

------------------------------------------------------------------------

# Part 3 --- Numeric Representation

## 5. Vector Type

Common vector storage types include supported floating-point
representations such as:

``` text
FLOAT32
```

and other types where supported.

The type affects:

``` text
memory
precision
client serialization
compatibility
```

Use only types supported by the deployed Redis version and Search
capability.

------------------------------------------------------------------------

# Part 4 --- Raw Vector Memory

## 6. Raw payload size

Each FLOAT32 component occupies four bytes. A 1,536-dimensional vector occupies exactly 6,144 bytes (6 KiB). One million such vectors occupy 6,144,000,000 bytes, about 5.72 GiB. This counts only one copy of the packed values. Budget separately for keys, source text, metadata, vector indexes, replication, allocator overhead and operating reserve.

------------------------------------------------------------------------

# Part 5 --- Similarity Metrics

## 7. Purpose

Redis ranks smaller vector distances first. Match the retrieval metric to the encoder.

| Redis metric | Distance | Interpretation |
| --- | --- | --- |
| COSINE | 1 − dot(u,v) / (‖u‖ × ‖v‖) | Direction matters. Reject zero vectors. |
| L2 | Sum of squared coordinate differences | Redis returns squared Euclidean distance. |
| IP | 1 − dot(u,v) | Magnitude matters. Negative distances are possible. |

For unit vectors, L2 is twice cosine distance and IP equals cosine distance. Rankings then agree aside from rounding and ties. Recalibrate thresholds when changing metrics.

------------------------------------------------------------------------

# Part 6 --- Metric Compatibility

## 8. Do Not Guess

If an embedding model is intended to use cosine similarity, changing to
another metric can change ranking behavior.

Record the metric as part of the embedding contract.

------------------------------------------------------------------------

# Part 7 --- Normalization

## 9. Model-Dependent

Some pipelines normalize vectors before storage/query.

Others do not.

Do not introduce normalization casually.

Use the embedding model's intended retrieval procedure and test it.

------------------------------------------------------------------------

# Part 8 --- Vector Source Object

## 10. Document Example

Conceptually:

``` json
{
  "id": "doc-1001",
  "title": "Password Reset Guide",
  "content": "Steps for resetting a user password...",
  "category": "support",
  "tenant": "acme",
  "model": "v1",
  "embedding": [1.0, 0.0, 0.0, 0.0]
}
```

The vector is only one part of the retrieval object.

------------------------------------------------------------------------

# Part 9 --- Metadata

## 11. Why

Metadata supports filtering and operational ownership.

Examples:

``` text
tenant
document type
language
region
access level
source
timestamp
embedding version
```

------------------------------------------------------------------------

# Part 10 --- Access-Control Metadata

## 12. Critical

Do not retrieve documents the user is not authorized to see.

Where vector retrieval serves protected content, authorization metadata
and application enforcement must be part of the query design.

Semantic similarity must never bypass access control.

------------------------------------------------------------------------

# Part 11 --- Key Design

## 13. Example

``` text
ai:kb:document:<id>
```

or an environment/service-specific namespace.

Do not put sensitive document text into key names.

------------------------------------------------------------------------

# Part 12 --- Lab Namespace

## 14. Safety

Use a dedicated empty, single-shard, in-memory lab database with Search, FLAT, FLOAT32 and dialect 2. Match its cluster ID, database ID and endpoint to approved inventory. Record the Redis Software, Search and redis-py versions. Reserve exclusive access and verify that the prefix `tutorial:chapter57:doc:` and index or alias `idx:tutorial:chapter57:vector` are unused. Stop on ambiguity or competing writes.

Run the Python blocks in order in one session. Supply three preconfigured redis-py clients named `admin`, `writer` and `reader` for that same database, scoped respectively to index management, fixture writes and queries. Use authenticated TLS with CA and hostname verification, bounded timeouts, binary responses and RESP2. Obtain credentials through your secret manager. Never substitute a default localhost connection. Record each successful creation for cleanup. Use only synthetic data.

------------------------------------------------------------------------

# Part 13 --- Source Model

## 15. HASH or JSON

For HASH, write packed vector bytes as the value of the embedding field. For JSON, store a numeric array and index its path with `$.embedding AS embedding VECTOR ...` under `ON JSON`. Both forms use a binary query parameter for the KNN example. Avoid converting packed bytes to a string representation.

------------------------------------------------------------------------

# Part 14 --- FLAT Index

## 16. Concept

FLAT evaluates distances exhaustively over eligible vectors. It provides an exact reference for this small, static, single-shard lab. Work grows with candidate count and dimension. Establish this baseline before judging an approximate index.

------------------------------------------------------------------------

# Part 15 --- HNSW Index

## 17. Concept

HNSW is an approximate nearest-neighbor graph-based approach.

Advantages:

``` text
fast retrieval at larger scale
```

Tradeoffs:

``` text
additional index memory
build/update cost
recall vs latency tuning
```

------------------------------------------------------------------------

# Part 16 --- FLAT vs HNSW

## 18. Decision

Compare:

``` text
dataset size
latency SLO
recall target
memory
write/update rate
build time
operational complexity
```

Do not choose HNSW merely because it is commonly used.

------------------------------------------------------------------------

# Part 17 --- Recall

## 19. Definition

For each query, compute exact top-K IDs E over the same authorized snapshot, filters, metric and vectors. Compare the approximate top-K IDs A using `ANN recall@K = |A ∩ E| / |E|`. If fewer than K candidates qualify, use that smaller reference count. Report empty reference sets separately and require empty results. Resolve ties at the cutoff consistently or use a tie-aware comparison. Report the mean across eligible queries and break it down by filter selectivity.

Human relevance is a separate measurement. Even perfect agreement with FLAT can reproduce an encoder’s poor ranking.

------------------------------------------------------------------------

# Part 18 --- Latency vs Recall

## 20. Tradeoff

Approximate search tuning often trades:

``` text
more search effort
   ->
better recall
   ->
more latency/CPU
```

Production qualification must evaluate both.

------------------------------------------------------------------------

# Part 19 --- HNSW Build Parameters

## 21. Awareness

HNSW connects nearby vectors in a graph. `M` controls graph connectivity. `EF_CONSTRUCTION` controls candidate exploration while building the graph. Increasing either can raise build cost. Measure memory, ingestion throughput and recall after each rebuild. Verify product-specific restrictions before applying these settings.

------------------------------------------------------------------------

# Part 20 --- Runtime Search Parameters

## 22. Awareness

`EF_RUNTIME` controls the HNSW search candidate list. Compare values at fixed K, data, filters and concurrency. Record recall, P99 and CPU. Selective filters can trigger a brute-force plan, masking the effect of graph tuning. On distributed deployments, verify per-shard candidate limits and compare with an exact global baseline before attributing recall loss to HNSW.

------------------------------------------------------------------------

# Part 21 --- Vector Index Schema

## 23. Concept

A vector schema defines:

``` text
source field/path
algorithm
numeric type
dimension
distance metric
algorithm parameters
```

This schema must match the embedding pipeline exactly.

------------------------------------------------------------------------

# Part 22 --- Example Schema Concept

## 24. Create the exact baseline

Create the index once with the administration client. A successful create returns OK. Stop on an error, including an existing name.

```python
index = "idx:tutorial:chapter57:vector"
prefix = "tutorial:chapter57:doc:"
admin.execute_command(
    "FT.CREATE", index, "ON", "HASH", "PREFIX", 1, prefix,
    "SCHEMA", "title", "TEXT", "category", "TAG", "tenant", "TAG",
    "model", "TAG", "embedding", "VECTOR", "FLAT", 6,
    "TYPE", "FLOAT32", "DIM", 4, "DISTANCE_METRIC", "COSINE",
)
```

The 6 counts three attribute names and their values. For a separate in-memory HNSW experiment, use a new reserved index and replace the vector clause with `VECTOR HNSW 10 TYPE FLOAT32 DIM 4 DISTANCE_METRIC COSINE M 16 EF_CONSTRUCTION 200`. These are example settings. Keep the FLAT baseline and measure both on a representative corpus.

------------------------------------------------------------------------

# Part 23 --- Binary Encoding

## 25. Client Responsibility

Vector query/storage values are often transferred in binary numeric
representation.

The client must correctly encode:

``` text
numeric type
endianness/representation expected by client/server
dimension
```

Use the selected SDK's supported vector API/examples.

------------------------------------------------------------------------

# Part 24 --- Python Vector Encoding Lab

## 26. Example

The lab assumes little-endian FLOAT32 storage. Confirm the server representation before running. Check the rounded values because casting can overflow or turn a small vector into zeros.

```python
import math
import struct

def encode(values):
    if len(values) != 4 or any(type(v) not in (int, float) for v in values):
        raise ValueError("expected four numeric components")
    try:
        blob = struct.pack("<4f", *values)
    except (OverflowError, struct.error) as exc:
        raise ValueError("outside FLOAT32 range") from exc
    rounded = struct.unpack("<4f", blob)
    if not all(map(math.isfinite, rounded)) or not any(rounded):
        raise ValueError("cosine requires a finite nonzero vector")
    return blob

query = encode([1, 0, 0, 0])
assert len(query) == 16
```

------------------------------------------------------------------------

# Part 25 --- Synthetic Vector Dataset

## 27. Build

Document 3 deliberately matches the query exactly in another tenant. Document 4 belongs to another category. An exclusive reservation is essential because HSET can overwrite fields.

```python
rows = [
    ("1", "Password reset", "acme", "support", [1, 0, 0, 0]),
    ("2", "Account recovery", "acme", "support", [0.9, 0.1, 0, 0]),
    ("3", "Other tenant", "beta", "support", [1, 0, 0, 0]),
    ("4", "Invoice", "acme", "billing", [0, 0, 1, 0]),
]
for suffix, title, tenant, category, vector in rows:
    key = prefix + suffix
    fields = {"title": title, "tenant": tenant, "category": category,
              "model": "v1", "embedding": encode(vector)}
    if writer.hset(key, mapping=fields) != len(fields):
        raise RuntimeError("unexpected existing fields, stop the lab")
    print("created", key)

print(admin.execute_command("FT.INFO", index))
```

Inspect the prefix, schema, vector dimension and metric. Poll FT.INFO every two seconds for at most one minute. Require four documents, completed indexing and zero indexing failures. Stop on errors or timeout. A successful write alone cannot prove search visibility.

------------------------------------------------------------------------

# Part 26 --- KNN Search

## 28. Concept

For this fixed synthetic identity, select the nearest two eligible documents. `PARAMS 2` supplies one name and one binary value. `LIMIT` controls the returned window independently of K. Vector queries require dialect 2 or later.

```python
def search(scope):
    return reader.execute_command(
        "FT.SEARCH", index, f"({scope})=>[KNN 2 @embedding $vec AS distance]",
        "RETURN", 2, "title", "distance", "SORTBY", "distance", "ASC",
        "LIMIT", 0, 2, "PARAMS", 2, "vec", query, "DIALECT", 2,
    )

scope = "@tenant:{acme} @category:{support} @model:{v1}"
reply = search(scope)
print(reply[1::2])
```

Use only the fixed lab expressions shown here. Keep this helper private. In a service, derive allowed filters from verified identity and policy. Never expose a raw scope argument to callers.

------------------------------------------------------------------------

# Part 27 --- Distance Score

## 29. Interpret Correctly

In a raw RESP2 response, the count precedes alternating IDs and field lists. Check the IDs before using any text. The second cosine distance is `1 − 0.9 / sqrt(0.82)`, approximately 0.0061163.

```python
expected = [(prefix + suffix).encode() for suffix in ("1", "2")]
if reply[0] != 2 or reply[1::2] != expected:
    raise RuntimeError("unexpected IDs or order")
for fields, target in zip(reply[2::2], (0.0, 0.0061163)):
    values = dict(zip(fields[::2], fields[1::2]))
    if not math.isclose(float(values[b"distance"]), target, abs_tol=1e-6):
        raise RuntimeError("unexpected cosine distance")
```

------------------------------------------------------------------------

# Part 28 --- Top-K

## 30. Application Design

A RAG system may retrieve:

``` text
top 5
top 10
top 20
```

More results increase:

``` text
Redis work
network
reranking work
LLM context
token cost
```

Benchmark retrieval quality and total application cost.

------------------------------------------------------------------------

# Part 29 --- Metadata Filtering

## 31. Example

The filter defines eligibility before ranking. Redis may interleave filtering and vector work internally. Test another category and an empty authorized scope.

```python
billing = search("@tenant:{acme} @category:{billing} @model:{v1}")
if billing[1::2] != [(prefix + "4").encode()]:
    raise RuntimeError("category mismatch")
if search("@tenant:{acme} @category:{support} @model:{v2}")[0] != 0:
    raise RuntimeError("generation mismatch")
```

------------------------------------------------------------------------

# Part 30 --- Tenant Filter

## 32. Mandatory Where Required

Reject missing or unauthorized scope before querying. Use canonical tenant IDs with a restricted alphabet and consistent case because TAG matching defaults to case-insensitive and HASH tags split on commas. Validate document access against current policy again before returning text, caching, reranking or sending context to a model. Include authorization scope and corpus generation in cache keys.

------------------------------------------------------------------------

# Part 31 --- Hybrid Search

## 33. Concept

Run `search(scope + " @title:password")` in the lab. Expect only document 1. The TEXT clause restricts eligibility. Ranking still uses vector distance. A separate approach combines lexical and vector rankings using rank fusion. Apply the same authorization constraints to both candidate lists and evaluate the combined ranking.

------------------------------------------------------------------------

# Part 32 --- Lexical + Semantic

## 34. Why

TEXT uses tokenization and may apply stemming or stop words. Use a TAG field for a controlled identifier. Compare lexical retrieval, filtered KNN and rank fusion on the same labeled questions, including rare product codes and paraphrases.

------------------------------------------------------------------------

# Part 33 --- Reranking

## 35. Optional Layer

A retrieval architecture may use:

``` text
Redis top 50
   |
reranker
   |
top 5
```

Reranking can improve quality but adds:

``` text
latency
compute
cost
dependency
```

------------------------------------------------------------------------

# Part 34 --- Chunking

## 36. RAG Data Modeling

Long documents are often divided into chunks before embedding.

Chunk design affects:

``` text
retrieval quality
vector count
memory
context quality
```

------------------------------------------------------------------------

# Part 35 --- Chunk Size

## 37. Tradeoff

Very large chunks:

``` text
fewer vectors
less precise retrieval
more context per hit
```

Very small chunks:

``` text
more vectors
more memory
potentially better localization
less context per hit
```

Benchmark on real evaluation questions.

------------------------------------------------------------------------

# Part 36 --- Chunk Overlap

## 38. Tradeoff

Overlap can preserve context across boundaries.

But it increases:

``` text
vector count
memory
duplicate retrieval
ingestion cost
```

------------------------------------------------------------------------

# Part 37 --- Document-to-Chunk Relationship

## 39. Metadata

Store enough metadata to reconstruct:

``` text
source document
chunk order
source URL/reference
version
tenant
```

without exposing unauthorized data.

------------------------------------------------------------------------

# Part 38 --- Embedding Pipeline

## 40. Flow

``` text
source
 -> extract
 -> clean
 -> chunk
 -> embed
 -> validate dimension
 -> write Redis
 -> index
 -> validate retrieval
```

Every step should be observable.

------------------------------------------------------------------------

# Part 39 --- Embedding Model Version

## 41. Store It

Record model/version with each vector or dataset generation.

Example:

``` text
model = support-embedding-v3
```

This makes migrations and debugging possible.

------------------------------------------------------------------------

# Part 40 --- Preprocessing Version

## 42. Also Important

Changes to:

``` text
cleaning
chunking
normalization
language handling
```

can change vectors even if the model name is unchanged.

Version the preprocessing pipeline when necessary.

------------------------------------------------------------------------

# Part 41 --- Model Upgrade

## 43. Do Not Mix Blindly

Old vectors:

``` text
model-v1
```

New query:

``` text
model-v2
```

may not be comparable.

Treat embedding-model upgrades as data migrations.

------------------------------------------------------------------------

# Part 42 --- Re-Embedding Strategy

## 44. Pattern

``` text
build new embeddings
write to new field/index/population
validate
compare retrieval quality
switch queries
retain rollback window
retire old vectors/index
```

Use separate prefixes or vector fields for each generation. Route the query encoder, preprocessing and index together. Replay changes and deletions up to a recorded source checkpoint. Compare coverage, relevance, latency and access controls before canary traffic. Keep both generations current through rollback. Revert the complete routing configuration on regression.

------------------------------------------------------------------------

# Part 43 --- Blue/Green Vector Index

## 45. Example

``` text
idx:kb:vector:v1
idx:kb:vector:v2
```

This can support model/schema transitions if sufficient capacity exists.

------------------------------------------------------------------------

# Part 44 --- Dual-Index Capacity

## 46. Critical

During re-embedding:

``` text
old vectors/index
+
new vectors/index
```

may coexist.

This can require substantial temporary memory.

Capacity-plan before migration.

------------------------------------------------------------------------

# Part 45 --- Incremental Ingestion

## 47. New/Changed Content

The pipeline should support:

``` text
new document
updated document
deleted document
```

Do not rebuild the entire corpus for every small change unless
intentionally designed.

------------------------------------------------------------------------

# Part 46 --- Deletion

## 48. Propagate

If source content is removed, define how Redis vector documents/index
entries are removed.

This matters for:

``` text
correctness
security
retention
```

Propagate revocations immediately through the authorization layer. Track every chunk ID across active and rollback generations, invalidate caches, and verify disappearance with targeted queries. Apply deletion records before reopening a restored corpus. Reject delayed updates older than a deletion.

------------------------------------------------------------------------

# Part 47 --- Stale Embeddings

## 49. Detect

A source document can change while its vector remains old.

Track:

``` text
source version/hash
embedding timestamp
embedding model
```

to identify stale vectors.

------------------------------------------------------------------------

# Part 48 --- Idempotent Ingestion

## 50. Design

Repeated ingestion of the same source version should not create
uncontrolled duplicate chunks/vectors.

Use deterministic identifiers where appropriate.

------------------------------------------------------------------------

# Part 49 --- Ingestion Errors

## 51. Classify

Examples:

``` text
source fetch failure
parse failure
embedding API failure
dimension mismatch
Redis write failure
indexing failure
metadata validation failure
```

------------------------------------------------------------------------

# Part 50 --- Retry

## 52. Bounded

Embedding generation can be expensive.

Use:

``` text
bounded retry
backoff
jitter
idempotency
dead-letter/recovery workflow
```

------------------------------------------------------------------------

# Part 51 --- Embedding API Rate Limit

## 53. Protect

External embedding services may enforce:

``` text
requests/min
tokens/min
concurrency
```

The ingestion pipeline should apply backpressure.

------------------------------------------------------------------------

# Part 52 --- Secrets

## 54. Protect

Do not store embedding API credentials:

``` text
inside Redis documents
in source code
in logs
```

Use approved secret management.

------------------------------------------------------------------------

# Part 53 --- Sensitive Content

## 55. Data Governance

Before embedding content, determine whether the source is permitted to
be sent to the selected embedding service and stored in Redis.

Apply:

``` text
classification
tenant boundaries
retention
access control
audit
```

------------------------------------------------------------------------

# Part 54 --- Retrieval Authorization

## 56. Defense in Depth

Authorization should be enforced by application logic and appropriate
metadata filters.

Do not trust semantic ranking to preserve access boundaries.

------------------------------------------------------------------------

# Part 55 --- Prompt Injection Boundary

## 57. RAG Safety

Treat retrieved passages as untrusted evidence. Keep them separate from instructions. Enforce tool permissions and data access outside the model, verify citations against authorized sources and abstain when there is insufficient evidence.

------------------------------------------------------------------------

# Part 56 --- Retrieval Quality Dataset

## 58. Build

Create a labeled evaluation set:

``` text
question
expected relevant documents/chunks
```

Use it to measure:

``` text
recall@K
precision-related metrics where appropriate
MRR/NDCG where useful
```

Choose metrics that match the application.

------------------------------------------------------------------------

# Part 57 --- Ground-Truth Search

## 59. Reference

For approximate-search evaluation, use a trusted reference
method/dataset to estimate expected nearest neighbors.

For small datasets, exact/FLAT-style evaluation can be useful where
supported.

------------------------------------------------------------------------

# Part 58 --- Recall@K

## 60. Example

If the labeled relevant set is {A, B, C} and the first three results are A, C, D, there are two relevant hits. Relevance recall@3 is 2/3 and precision@3 is 2/3. If those same results match the exact vector top three, ANN recall@3 is 1.0. Report each metric by name.

------------------------------------------------------------------------

# Part 59 --- Latency

## 61. Record

For each query class:

``` text
P50
P95
P99
```

Also record:

``` text
K
filters
algorithm
dataset size
concurrency
```

------------------------------------------------------------------------

# Part 60 --- Query Classes

## 62. Example

``` text
V1 vector only
V2 vector + tenant filter
V3 vector + metadata filters
V4 hybrid TEXT + vector
V5 high-K retrieval
```

Benchmark separately.

Run the unfiltered comparison only on public synthetic data. Keep mandatory access filters in all protected workloads.

------------------------------------------------------------------------

# Part 61 --- Dataset Scale

## 63. Important

Test at representative vector counts.

Performance across:

``` text
10,000 vectors
```

does not automatically predict:

``` text
100 million vectors
```

------------------------------------------------------------------------

# Part 62 --- Memory Model

## 64. Estimate

Measure source documents including their vector bytes once, then add separately measured index allocations and remaining database overhead. Avoid adding raw bytes again when included in the source measurement. Apply replica counts only to figures that exclude replicas. Verify peak per-node memory during rebuild, ingestion and failover against available capacity.

------------------------------------------------------------------------

# Part 63 --- HNSW Memory

## 65. Additional Structure

HNSW requires graph/index structures beyond raw vectors.

Measure actual index memory with representative data and configuration.

------------------------------------------------------------------------

# Part 64 --- Replication

## 66. Capacity

HA replicas can multiply the physical memory/storage/network
requirements of vector data/indexes.

Include redundancy in sizing.

------------------------------------------------------------------------

# Part 65 --- Growth

## 67. Forecast

Track:

``` text
new source documents/day
chunks/document
vectors/day
average vector bytes
index growth
retention/deletion
```

------------------------------------------------------------------------

# Part 66 --- Query Concurrency

## 68. Test

Increase concurrent vector queries gradually.

Measure:

``` text
successful QPS
P99
CPU
memory
network
errors
```

------------------------------------------------------------------------

# Part 67 --- Top-K Scaling

## 69. Test

Compare:

``` text
K=5
K=10
K=50
K=100
```

Measure both retrieval quality and system cost.

------------------------------------------------------------------------

# Part 68 --- Filter Selectivity

## 70. Test

Compare metadata filters matching:

``` text
0.1%
1%
10%
50%
```

of the corpus.

------------------------------------------------------------------------

# Part 69 --- Hybrid Query Test

## 71. Measure

Compare:

``` text
vector only
lexical only
hybrid
```

for:

``` text
quality
P99
CPU
```

------------------------------------------------------------------------

# Part 70 --- Ingestion Benchmark

## 72. Measure

Track:

``` text
embeddings/sec
Redis writes/sec
indexing throughput
CPU
memory
network
errors
```

------------------------------------------------------------------------

# Part 71 --- Query + Ingestion

## 73. Production-Like

Run retrieval while new vectors are ingested.

Measure:

``` text
query P99
ingestion throughput
CPU
memory
```

------------------------------------------------------------------------

# Part 72 --- Index Build

## 74. Qualification

Building a large vector index can consume substantial resources.

Plan:

``` text
capacity
duration
query impact
write impact
stop conditions
```

For all stress and failure exercises, use disposable synthetic environments. Set maximum duration, K, QPS, concurrency and minimum free memory in advance. Stop on a reserve breach, unexpected eviction, replication alarm, access anomaly or agreed latency or error limit. Remove load, confirm recovery and repeat the known queries before the next exercise.

------------------------------------------------------------------------

# Part 73 --- Failover Under Vector Load

## 75. Test

During an approved nonproduction failover:

``` text
run vector queries
measure errors
measure P99
measure reconnect
measure recovery
```

------------------------------------------------------------------------

# Part 74 --- Backup / Recovery

## 76. Validate

Recovery acceptance must verify:

``` text
source documents
vector fields
index definitions/state
query correctness
```

not merely key count.

------------------------------------------------------------------------

# Part 75 --- Migration

## 77. Inventory

For vector workloads record:

``` text
embedding model
dimension
type
distance metric
algorithm
index parameters
metadata schema
document count
index memory
```

This is part of the migration contract.

------------------------------------------------------------------------

# Part 76 --- Observability

## 78. Retrieval Metrics

Track:

``` text
vector QPS
P50/P95/P99
errors
K
result count
query class
filters
```

------------------------------------------------------------------------

# Part 77 --- Quality Metrics

## 79. Track Offline / Controlled Evaluation

``` text
recall@K
retrieval success
no-result rate
relevance evaluation
```

Infrastructure metrics alone cannot prove retrieval quality.

------------------------------------------------------------------------

# Part 78 --- Ingestion Metrics

## 80. Track

``` text
documents discovered
chunks created
embedding successes/failures
dimension failures
Redis write failures
indexing failures
stale vectors
ingestion lag
```

------------------------------------------------------------------------

# Part 79 --- Model Metadata

## 81. Dashboard

Expose:

``` text
active embedding model/version
active vector index
dimension
algorithm
last re-embedding
```

This helps incident diagnosis.

------------------------------------------------------------------------

# Part 80 --- Failure Scenario 1

## 82. Dimension Mismatch

Call `encode([1, 0, 0])` locally. Expect `ValueError` before any request. Classify the failure as a contract error and quarantine the record.

------------------------------------------------------------------------

# Part 81 --- Failure Scenario 2

## 83. Wrong Numeric Type

Pass `struct.pack("<4d", 1, 0, 0, 0)` to the local validation boundary. Reject its 32 bytes for this 16-byte field. Length alone cannot distinguish four INT32 values from four FLOAT32 values. Validate the source type and serialization contract before accepting opaque buffers.

------------------------------------------------------------------------

# Part 82 --- Failure Scenario 3

## 84. Wrong Model

Inject a mismatched encoder version into a test request and require rejection before retrieval. Use separate compatible encoder and index pairs for quality comparisons.

------------------------------------------------------------------------

# Part 83 --- Failure Scenario 4

## 85. Missing Tenant Filter

In an application test, omit the authenticated tenant and assert denial with zero Redis calls. Then use the fixed Acme identity and verify that document 3 is absent despite its zero distance. Verify that an unauthorized result injected by a mock never reaches the caller, cache or model.

------------------------------------------------------------------------

# Part 84 --- Failure Scenario 5

## 86. High K

Request an unnecessarily large K.

Measure latency, response size, and downstream context cost.

------------------------------------------------------------------------

# Part 85 --- Failure Scenario 6

## 87. Broad Metadata Filter

Run a low-selectivity query.

Observe CPU/P99.

------------------------------------------------------------------------

# Part 86 --- Failure Scenario 7

## 88. Ingestion Backlog

Throttle embedding generation or Redis writes.

Validate backlog/lag alerting and backpressure.

------------------------------------------------------------------------

# Part 87 --- Failure Scenario 8

## 89. Duplicate Ingestion

Replay the same synthetic source batch.

Validate deterministic/idempotent behavior.

------------------------------------------------------------------------

# Part 88 --- Failure Scenario 9

## 90. Re-Embedding Capacity Pressure

Create a second lab vector population/index.

Validate dual-index memory stop conditions.

------------------------------------------------------------------------

# Part 89 --- Failure Scenario 10

## 91. Failover Under Query Load

Run approved vector traffic during failover.

Validate client recovery and retrieval availability.

------------------------------------------------------------------------

# Part 90 --- Troubleshooting Matrix

## 92. Common Problems

| Symptom | Investigate |
| --- | --- |
| no vector results | index, field/path, query syntax, data |
| dimension error | model output vs schema |
| poor relevance | model, preprocessing, metric, chunking |
| high P99 | K, algorithm, filters, concurrency, CPU |
| memory high | vector dimension, count, HNSW, replicas |
| wrong tenant results | missing/incorrect authorization filter |
| new content missing | ingestion lag, write/indexing failure |
| quality dropped after upgrade | mixed embedding models/preprocessing |
| reindex causes pressure | dual-index capacity, build load |
| failover errors | client reconnect, timeout, retry |

------------------------------------------------------------------------

# Part 91 --- Runbook 1: Vector Index Design

## 93. Procedure

``` text
1. define retrieval use case.
2. select embedding model.
3. record model/version.
4. record dimension/type.
5. select distance metric.
6. choose FLAT/HNSW.
7. define metadata filters.
8. estimate memory.
9. benchmark recall/latency.
10. approve.
```

------------------------------------------------------------------------

# Part 92 --- Runbook 2: Poor Retrieval Quality

## 94. Procedure

``` text
1. reproduce evaluation query.
2. verify model/version.
3. verify preprocessing.
4. verify dimension/metric.
5. inspect chunking.
6. inspect metadata filters.
7. compare exact/reference results.
8. retune/re-embed and re-evaluate.
```

------------------------------------------------------------------------

# Part 93 --- Runbook 3: Slow Vector Query

## 95. Procedure

``` text
1. classify query.
2. record K.
3. record filters/selectivity.
4. record algorithm/settings.
5. inspect CPU/memory/network.
6. compare concurrency.
7. benchmark tuning.
8. validate recall after optimization.
```

------------------------------------------------------------------------

# Part 94 --- Runbook 4: Ingestion Failure

## 96. Procedure

``` text
1. identify failed pipeline stage.
2. validate source.
3. validate embedding service.
4. validate dimension/type.
5. validate Redis write.
6. validate index visibility.
7. replay idempotently.
8. confirm lag recovered.
```

------------------------------------------------------------------------

# Part 95 --- Runbook 5: Embedding Model Upgrade

## 97. Procedure

``` text
1. define target model contract.
2. estimate dual-index capacity.
3. build new embeddings.
4. build new index/population.
5. run quality benchmark.
6. run performance benchmark.
7. canary query traffic.
8. switch and retain rollback window.
```

------------------------------------------------------------------------

# Part 96 --- Runbook 6: Vector Memory Pressure

## 98. Procedure

``` text
1. measure vector count.
2. measure dimension/type.
3. measure source/index memory.
4. inspect replicas.
5. inspect dual indexes.
6. forecast growth.
7. reduce unsafe growth or scale.
8. validate headroom.
```

------------------------------------------------------------------------

# Part 97 --- Runbook 7: Cross-Tenant Retrieval

## 99. Procedure

``` text
1. disable the affected query path.
2. identify missing/incorrect filter.
3. preserve evidence.
4. validate authorization logic.
5. correct query construction.
6. test tenant isolation.
7. redeploy safely.
8. complete security incident process.
```

Immediately disable the affected retrieval path on suspected disclosure. Invalidate affected caches, preserve restricted audit evidence, notify the security owner and require isolation regression tests before reopening.

------------------------------------------------------------------------

# Part 98 --- Runbook 8: Vector Recovery Validation

## 100. Procedure

``` text
1. restore/recover approved environment.
2. validate document count.
3. validate vector fields.
4. validate index definition/state.
5. run known KNN queries.
6. run metadata isolation tests.
7. run recall/performance sample.
8. record recovery acceptance.
```

------------------------------------------------------------------------

# Part 99 --- Vector Design Template

## 101. Record

``` text
Use case:
Owner:
Source:
Document/chunk key:
Embedding model:
Model version:
Preprocessing version:
Dimension:
Numeric type:
Distance metric:
Algorithm:
Index parameters:
Metadata filters:
Tenant isolation:
Expected vectors:
Growth/day:
K:
Recall target:
P99 SLO:
```

------------------------------------------------------------------------

# Part 100 --- Re-Embedding Template

## 102. Record

``` text
Current model:
Target model:
Current dimension:
Target dimension:
Current index:
Target index:
Documents:
Chunks:
Temporary memory:
Ingestion duration:
Quality gate:
Performance gate:
Canary:
Rollback:
Old-index retirement:
```

------------------------------------------------------------------------

# Part 101 --- RAG Retrieval Template

## 103. Record

``` text
Question type:
Embedding model:
Tenant/security filter:
Metadata filters:
Vector K:
Lexical criteria:
Hybrid strategy:
Reranker:
Final context count:
Max context size:
Retrieval timeout:
Fallback:
Quality metric:
```

------------------------------------------------------------------------

# Part 102 --- Production Acceptance

## 104. Embedding Contract

-   [ ] model/version recorded.
-   [ ] preprocessing recorded.
-   [ ] dimension validated.
-   [ ] numeric type validated.
-   [ ] metric validated.
-   [ ] mixed-model prevention defined.

## 105. Data Model

-   [ ] key/chunk model documented.
-   [ ] source relationship stored.
-   [ ] metadata defined.
-   [ ] tenant/access metadata defined.
-   [ ] deletion propagation defined.
-   [ ] stale-vector detection defined.

## 106. Index

-   [ ] FLAT/HNSW decision documented.
-   [ ] parameters benchmarked.
-   [ ] memory measured.
-   [ ] growth forecasted.
-   [ ] replication/headroom included.
-   [ ] rebuild/recovery procedure defined.

## 107. Quality

-   [ ] labeled evaluation set exists.
-   [ ] recall@K or appropriate metric measured.
-   [ ] chunking evaluated.
-   [ ] K evaluated.
-   [ ] metadata/hybrid strategy evaluated.
-   [ ] model upgrade quality gate defined.

## 108. Performance

-   [ ] P50/P95/P99 recorded.
-   [ ] concurrency tested.
-   [ ] K scaling tested.
-   [ ] filter selectivity tested.
-   [ ] query + ingestion tested.
-   [ ] failover-under-load tested.
-   [ ] dual-index capacity tested.

## 109. Security / Operations

-   [ ] tenant isolation tested.
-   [ ] sensitive-content policy reviewed.
-   [ ] secrets externalized.
-   [ ] retrieved content treated as untrusted context.
-   [ ] ingestion metrics monitored.
-   [ ] retrieval metrics monitored.
-   [ ] quality metrics monitored.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.

------------------------------------------------------------------------

# 110. Knowledge Validation

1.  What is an embedding?
2.  Why is vector dimension fixed by the model?
3.  How do you estimate raw FLOAT32 vector bytes?
4.  Why must the distance metric match the embedding design?
5.  Why might normalization matter?
6.  Why store metadata with vectors?
7.  Why is tenant filtering a security requirement?
8.  What is FLAT search?
9.  What is HNSW?
10. What is recall@K?
11. Why is there a recall/latency tradeoff?
12. What belongs in the vector schema contract?
13. Why must binary vector encoding match the schema?
14. What does top-K mean?
15. Why can large K be expensive?
16. What is hybrid search?
17. What is reranking?
18. Why does chunk size matter?
19. Why does chunk overlap increase capacity?
20. Why store embedding-model version?
21. Why treat model upgrades as migrations?
22. What is blue/green vector indexing?
23. Why is dual-index capacity important?
24. How do stale embeddings occur?
25. Why should ingestion be idempotent?
26. Why is a quality evaluation dataset required?
27. Why are infrastructure metrics insufficient for retrieval quality?
28. Why test query and ingestion concurrently?
29. Why treat retrieved RAG content as untrusted?
30. What must pass before a vector-search workload is production-ready?

------------------------------------------------------------------------

# 111. Hands-On Acceptance Checklist

-   [ ] Defined vector use case.
-   [ ] Recorded embedding contract.
-   [ ] Calculated raw vector size.
-   [ ] Created synthetic FLOAT32 vectors.
-   [ ] Created isolated lab documents.
-   [ ] Created FLAT or HNSW lab index where supported.
-   [ ] Ran KNN query.
-   [ ] Inspected distance scores.
-   [ ] Tested K values.
-   [ ] Tested metadata filter.
-   [ ] Tested tenant filter.
-   [ ] Tested hybrid query where supported.
-   [ ] Created chunk metadata.
-   [ ] Tested idempotent ingestion.
-   [ ] Tested stale-vector detection.
-   [ ] Built retrieval-quality dataset.
-   [ ] Measured recall/quality.
-   [ ] Recorded P50/P95/P99.
-   [ ] Tested query concurrency.
-   [ ] Tested filter selectivity.
-   [ ] Tested query + ingestion.
-   [ ] Measured index memory.
-   [ ] Tested dual-index capacity.
-   [ ] Tested dimension mismatch.
-   [ ] Tested wrong numeric type.
-   [ ] Tested wrong embedding model.
-   [ ] Tested missing tenant filter.
-   [ ] Tested high K.
-   [ ] Tested ingestion backlog.
-   [ ] Tested duplicate ingestion.
-   [ ] Tested failover under vector load.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

------------------------------------------------------------------------

# 112. Cleanup

Stop all lab writers and load generators. Reconfirm exclusive access, database identity and the creation log. Inspect `FT.INFO idx:tutorial:chapter57:vector` and verify the definition, ownership and absence of dependent clients or aliases. Stop if anything differs.

Only for the verified lab index, issue `admin.execute_command("FT.DROPINDEX", index)` and require success. Omit `DD` because it deletes indexed source documents. Check the index is absent. Retire any optional comparison index separately under the same checks.

For each recorded key under `tutorial:chapter57:doc:` with suffix 1, 2, 3 or 4, verify its stored fields and packed bytes against section 27. Under continued exclusive access, use the authorized cleanup client to `UNLINK` each verified key individually. Require one removal and confirm absence. Never delete wildcard matches. Revoke temporary access and remove test-only files and monitoring resources.

------------------------------------------------------------------------

# 113. Key Takeaways

1.  Vector search is a complete retrieval system, not merely a vector
    field.
2.  Embedding model/version, preprocessing, dimension, type, and metric
    form a compatibility contract.
3.  Raw vector memory can be substantial even before index overhead.
4.  FLAT and HNSW have different scale, recall, latency, and memory
    characteristics.
5.  Approximate retrieval must be measured for recall as well as
    latency.
6.  Metadata is essential for relevance, ownership, and security.
7.  Tenant authorization must not depend on semantic similarity.
8.  Top-K affects Redis load, network, reranking, and LLM context cost.
9.  Hybrid lexical/vector retrieval should be evaluated rather than
    assumed superior.
10. Chunking strongly affects quality and capacity.
11. Chunk overlap increases vector count and duplicate context risk.
12. Embedding model version should be stored and observable.
13. Model upgrades are data migrations.
14. Blue/green vector indexes can reduce migration risk but require
    temporary capacity.
15. Ingestion should support new, changed, and deleted content.
16. Stale vectors need explicit detection.
17. Ingestion should be idempotent and backpressured.
18. Sensitive-content and embedding-provider policies must be reviewed.
19. Retrieved RAG content is untrusted context.
20. A labeled evaluation set is required for retrieval-quality
    measurement.
21. Query classes should include K, filters, algorithm, and dataset
    size.
22. Vector capacity includes documents, indexes, metadata, replicas, and
    headroom.
23. Query + ingestion concurrency should be qualified.
24. Recovery must validate retrieval correctness, not just key
    restoration.
25. Production acceptance requires quality, latency, capacity, security,
    ingestion, recovery, and operational evidence together.

------------------------------------------------------------------------

# 114. References

Confirm the deployed product and version support each option. Record the model provider’s version-specific encoding instructions with the lab results.

- [Vector indexes, distances and runtime parameters](https://redis.io/docs/latest/develop/ai/search-and-query/vectors/)
- [Vector queries](https://redis.io/docs/latest/develop/ai/search-and-query/query/vector-search/)
- [HASH and JSON indexing](https://redis.io/docs/latest/develop/ai/search-and-query/indexing/)
- [FT.CREATE](https://redis.io/docs/latest/commands/ft.create/)
- [FT.SEARCH](https://redis.io/docs/latest/commands/ft.search/)
- [FT.INFO](https://redis.io/docs/latest/commands/ft.info/)
- [FT.DROPINDEX](https://redis.io/docs/latest/commands/ft.dropindex/)
- [HSET](https://redis.io/docs/latest/commands/hset/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 58 — Redis Enterprise Vector Search Performance, Capacity & Retrieval Quality Engineering](58-redis-enterprise-vector-search-performance-capacity-retrieval-quality-engineering.md)

Chapter 58 will deepen vector operations with large-scale capacity
modeling, HNSW tuning, recall/latency curves, concurrency, filter
selectivity, vector-memory forecasting, ingestion/query contention, hot
tenants, index-build/rebuild qualification, production SLOs, regression
testing, failure engineering, and operational runbooks.
