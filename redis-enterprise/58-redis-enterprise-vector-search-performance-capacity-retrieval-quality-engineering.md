# Chapter 58 — Redis Enterprise Vector Search Performance, Capacity & Retrieval Quality Engineering

[← Previous · 57](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 59 →](59-redis-enterprise-modules-capabilities-lifecycle-compatibility-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → Production Vector Performance Engineering\
**Audience:** AI Engineers, SREs, DBREs, Platform Engineers, Redis
Administrators, Performance Engineers, Application Architects\
**Lab type:** Vector capacity modeling, memory measurement, HNSW/FLAT
qualification, recall-latency testing, K/concurrency/filter scaling,
ingestion-query contention, hot-tenant testing, N-1/failover, soak
testing, regression analysis, failure injection, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

[Chapter 57](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) established how vector retrieval works.

This chapter answers the next production question:

``` text
How much vector workload can the Redis Enterprise deployment
safely support while meeting retrieval-quality and latency objectives?
```

Vector performance cannot be represented by one number.

A useful qualification model must consider:

``` text
vector count
dimension
numeric type
algorithm
index parameters
K
filter selectivity
query concurrency
ingestion rate
metadata indexes
replication
memory
CPU
network
retrieval quality
```

By the end of this chapter, you should be able to:

-   construct a vector capacity model.
-   estimate raw vector memory.
-   measure real index overhead.
-   establish retrieval-quality ground truth.
-   create recall/latency curves.
-   qualify FLAT and HNSW.
-   tune approximate-search behavior safely.
-   test K scaling.
-   test query concurrency.
-   test metadata-filter selectivity.
-   measure ingestion/query contention.
-   test hot-tenant behavior.
-   forecast corpus growth.
-   validate N-1 capacity.
-   test failover under vector load.
-   run soak and regression tests.
-   define vector SLOs and go-live gates.

------------------------------------------------------------------------

# 2. Core Production Principle

Vector search has two production outputs:

``` text
system performance
+
retrieval quality
```

A system that returns results in 2 ms but retrieves the wrong documents
is not healthy.

A system with excellent recall but unacceptable P99 latency is also not
healthy.

Production acceptance requires both.

------------------------------------------------------------------------

# Part 1 --- Performance Dimensions

## 3. Measure Together

At minimum:

``` text
QPS
P50
P95
P99
error rate
recall@K
CPU
memory
network
index size
ingestion rate
```

------------------------------------------------------------------------

# Part 2 --- Workload Contract

## 4. Record

``` text
vector count
dimension
type
distance metric
algorithm
K distribution
query QPS
peak QPS
concurrency
metadata filters
filter selectivity
ingestion/sec
update/sec
delete/sec
```

Without this contract, capacity results are difficult to reuse.

Use only an isolated, disposable lab with synthetic data. Verify cluster and database IDs against inventory, authenticated TLS, scoped access and exclusive ownership before loading. Reserve a fresh run prefix such as `tutorial:chapter58:r001:` and a separate index name per configuration. Record every created key, index and topology change. Stop on conflicts. Agree on section 70 limits and a rollback owner before any load or fault exercise.

Start with Chapter 57’s four-vector correctness check in its own namespace. For the capacity run, adapt the schema to the actual dimension, representation and run prefix. Generate a reproducible corpus with realistic vector neighborhoods, tenant skew, metadata and document sizes. Keep queries separate from indexed documents. The four-vector example cannot establish throughput.

------------------------------------------------------------------------

# Part 3 --- Raw Vector Memory

## 5. Formula

A packed FLOAT32 vector uses `dimension × 4` bytes. Ten million 768-dimensional vectors require `10,000,000 × 768 × 4 = 30,720,000,000` bytes, or 30.72 GB (28.61 GiB), for one raw copy. A JSON array may occupy a different amount of source memory.

------------------------------------------------------------------------

# Part 4 --- Other Numeric Types

## 6. Formula

Generalize:

``` text
raw_vector_bytes
=
vector_count
× dimension
× bytes_per_element
```

Use the exact supported type and representation.

------------------------------------------------------------------------

# Part 5 --- Total Capacity Model

## 7. Concept

Count each allocation once. The source HASH can already include the full embedding. A vector index may store another copy plus graph structures. Sum disjoint source and index measurements or measure their combined increase. Adding raw payload to a measurement that already contains it inflates the estimate. Keep database allocation, process resident memory and host capacity in separate columns.

------------------------------------------------------------------------

# Part 6 --- Measured Overhead

## 8. Prefer Measurement

Use the same memory metric and scope throughout. For an in-memory lab, measure a stable primary-only footprint at each stage. Use matching isolated runs for different schemas, with the same corpus, insertion order and empty baseline. Keep unrelated workloads out.

| Stage | Illustrative bytes | What is included |
| --- | ---: | --- |
| B | 200,000,000 | Empty baseline |
| S | 3,800,000,000 | One million source hashes including embeddings |
| V | 7,200,000,000 | Same source plus vector-only index |
| F | 7,700,000,000 | Same source plus one combined vector and metadata index |

The source increment is 3,600 bytes/vector. The vector-only index adds 3,400. The incremental cost of the combined schema is approximately 500 more. Use `(F − B) / 1,000,000 = 7,500` bytes/vector for this illustrative workload. Repeat at several sizes and retain the spread.

At each indexed stage inspect `FT.INFO` for the exact physical index. Check schema, completed indexing, expected document count and zero indexing failures. Confirm representative IDs and vector coverage separately, especially for multi-vector documents. Record `vector_index_sz_mb` where exposed as a diagnostic subset of the footprint. Track transient peak memory separately from settled usage.

------------------------------------------------------------------------

# Part 7 --- Sample Scaling

## 9. Caution

A small sample may not scale perfectly.

Test multiple sizes:

``` text
100k
1M
5M
```

where practical.

Observe whether bytes/vector remains stable.

------------------------------------------------------------------------

# Part 8 --- Replication

## 10. Physical Capacity

One primary and one full replica give two physical copies. Apply that multiplier only to a primary-only measurement. Check the deployed database memory limit semantics and whether dashboard totals already include replicas. Validate peak usage on each node using shard placement, host overhead, persistence and recovery requirements. Aggregate spare memory may be on the wrong nodes.

------------------------------------------------------------------------

# Part 9 --- Temporary Migration Capacity

## 11. Blue/Green

Measure the shared source once, then add the old and new generation-specific fields, keys and indexes, plus peak build buffers. Different dimensions or chunk sizes can make the new generation larger than the old one. A fixed doubling rule can underestimate peak demand.

------------------------------------------------------------------------

# Part 10 --- Headroom

## 12. Reserve

Production headroom supports:

``` text
bursts
growth
failures
recovery
maintenance
rebuild
rebalancing
```

Do not run steady state at the measured saturation boundary.

------------------------------------------------------------------------

# Part 11 --- Ground Truth

## 13. Quality Reference

Freeze document IDs, authorized filters, metric, preprocessing, query vectors and corpus snapshot. Compute exact top-K for each query using exhaustive distances over every eligible vector or a verified FLAT reference. For sharded retrieval merge sufficient candidates from every shard and verify against a global reference. A sample of queries can probe the full corpus. A smaller reference corpus changes the neighbors and must also be used by the candidate.

------------------------------------------------------------------------

# Part 12 --- Evaluation Queries

## 14. Representative

Use queries representing:

``` text
common intents
rare intents
short queries
long queries
tenant-specific queries
metadata-filtered queries
hard semantic cases
```

Do not tune against only easy examples.

------------------------------------------------------------------------

# Part 13 --- Recall@K

## 15. Example

For each nonempty exact result E and returned list A at the same K, compute `|set(A) ∩ set(E)| / |E|`. If fewer than K qualify, use that smaller reference size. Average per query, then report by tenant and filter class. Reject duplicate IDs and unauthorized results. Resolve tied distances with a documented tie policy. Check zero-eligible queries separately. Keep timeouts and failed queries visible in availability and completion metrics.

This offline Python example checks one completed request at a time. Inputs are already truncated to K. In a real benchmark, validate authorization independently from the index.

```python
def ann_recall(exact, returned, allowed, k):
    if type(k) is not int or k < 1:
        raise ValueError("invalid K")
    for ids in (exact, returned):
        if len(ids) > k or len(set(ids)) != len(ids):
            raise ValueError("invalid result list")
        if not set(ids) <= allowed:
            raise PermissionError("outside authorized scope")
    if not exact:
        if returned:
            raise ValueError("unexpected match")
        return None
    return len(set(exact) & set(returned)) / len(exact)

assert ann_recall(["a", "b", "c"], ["a", "c", "d"], set("abcd"), 3) == 2/3
assert ann_recall(["a"], ["a"], {"a"}, 10) == 1
assert ann_recall([], [], set(), 10) is None
```

------------------------------------------------------------------------

# Part 14 --- More Than Recall

## 16. Application Quality

Depending on the application, also consider:

``` text
MRR
NDCG
precision
success@K
human relevance labels
RAG answer quality
```

Use metrics that map to user value.

ANN recall measures agreement with exact vector ranking. Measure semantic relevance independently with human labels. For example, if the first relevant hit is third, its reciprocal rank is 1/3. Assign zero when no relevant hit appears in the evaluated window. Average over a fixed labeled query set to obtain MRR.

------------------------------------------------------------------------

# Part 15 --- Latency Distribution

## 17. Record

``` text
P50
P95
P99
P99.9 where needed
```

Do not qualify vector search using average latency alone.

Record units, sample counts and measurement windows. Use a monotonic clock and capture scheduled arrival, dispatch and completion. Report queue delay and end-to-end latency. Combine raw observations or compatible histograms before computing percentiles. Averaging node P99 values loses the distribution. Report timeouts, partial responses and dropped work alongside successful-request latency.

------------------------------------------------------------------------

# Part 16 --- Recall-Latency Curve

## 18. Goal

For each candidate tuning:

``` text
recall
vs
P99
```

Plot or tabulate results.

The goal is not maximum recall at any cost.

The goal is the required quality within the latency/resource envelope.

------------------------------------------------------------------------

# Part 17 --- FLAT Baseline

## 19. Purpose

Where practical, FLAT/exact-style retrieval can provide:

``` text
quality reference
small-scale latency baseline
```

At large scale, its resource/latency behavior may not meet production
requirements.

------------------------------------------------------------------------

# Part 18 --- HNSW Qualification

## 20. Measure

For each configuration record:

``` text
build time
index memory
ingestion/update cost
P99
recall
CPU
```

------------------------------------------------------------------------

# Part 19 --- HNSW Construction Parameters

## 21. Tradeoff

For an in-memory HNSW experiment, hold the dataset and insertion order constant. Vary `M` (graph connectivity) and `EF_CONSTRUCTION` (candidate exploration during graph construction) one at a time. Rebuild each variant. Compare build duration, peak and settled memory, ingestion rate and recall at the same runtime settings. Check release and database type restrictions first.

------------------------------------------------------------------------

# Part 20 --- Runtime Search Effort

## 22. Tradeoff

Sweep `EF_RUNTIME` on one HNSW index at fixed K, QPS and filters. Increasing the candidate list can improve recall and increase CPU and latency. On distributed deployments, record shard count, skew and `$SHARD_K_RATIO` where supported. Reducing per-shard candidates can omit global neighbors. Keep these settings fixed while testing HNSW search effort.

------------------------------------------------------------------------

# Part 21 --- Tuning Matrix

## 23. Example

These synthetic values demonstrate a decision at K=10 under identical load. They are teaching examples only. Assume recall ≥ 0.95, P99 ≤ 20 ms and maximum node CPU ≤ 75%, with all other gates satisfied.

| Run | EF_RUNTIME | ANN recall@10 | P99 ms | Peak node CPU | Decision |
| --- | ---: | ---: | ---: | ---: | --- |
| A | 20 | 0.91 | 9 | 48% | Recall too low |
| B | 50 | 0.96 | 15 | 62% | Meets example gates |
| C | 100 | 0.98 | 24 | 78% | Latency and CPU too high |

For the Chapter 57 HNSW variant, replace the KNN clause with `[KNN 10 @embedding $vec EF_RUNTIME 50 AS distance]`. Preserve the authorized filter, binary parameter, ascending distance sort and dialect 2. Set `LIMIT 0 10`. Run against a larger corpus with at least ten eligible documents. Repeat each configuration and report variation before selecting one.

------------------------------------------------------------------------

# Part 22 --- K Scaling

## 24. Test

Run:

``` text
K=1
K=5
K=10
K=25
K=50
K=100
```

Measure:

``` text
P99
CPU
response bytes
quality
downstream cost
```

Set the returned window explicitly to `LIMIT 0 K` with the actual integer substituted. The default page can truncate results above ten. Recompute exact neighbors at each K. Reject excessive K at the application boundary.

------------------------------------------------------------------------

# Part 23 --- Production K Distribution

## 25. Realistic

If:

``` text
90% queries use K=10
10% use K=50
```

the benchmark should reproduce that distribution.

------------------------------------------------------------------------

# Part 24 --- Concurrency

## 26. Step Test

Example:

``` text
1
10
25
50
100
200
```

concurrent query workers.

Hold each step long enough for stable measurements.

As a starting protocol, warm up for two minutes, measure for five minutes and repeat three times per safe step. Extend windows if rates drift or tail samples are sparse. A fixed worker pool issues fewer requests when responses slow. Add a bounded scheduled-arrival run at the target QPS and record scheduling delays, unsent requests and client saturation.

------------------------------------------------------------------------

# Part 25 --- Saturation Knee

## 27. Identify

Look for:

``` text
throughput growth slows
P99 rises sharply
CPU approaches limit
errors/timeouts appear
```

Define the safe operating envelope below this point.

------------------------------------------------------------------------

# Part 26 --- Filter Selectivity

## 28. Test

Compare filters matching approximately:

``` text
0.1%
1%
10%
50%
100%
```

of the corpus.

Filtered vector behavior can depend on product/version/query execution.

Measure it.

Define selectivity here as the fraction of the corpus eligible after all filters. Redis can evaluate distances directly for a small filtered set or search candidates in batches and apply filters. The execution path may change between workloads. Record eligible counts and observed behavior. Keep tenant and access filters mandatory for protected data.

------------------------------------------------------------------------

# Part 27 --- Tenant Filters

## 29. Production

If every production query includes:

``` text
tenant_id
```

then unfiltered benchmark results are insufficient.

Test actual tenant distributions.

------------------------------------------------------------------------

# Part 28 --- Small Tenant

## 30. Scenario

A tenant may own:

``` text
0.1%
```

of vectors.

Measure latency and recall with its required filter.

------------------------------------------------------------------------

# Part 29 --- Large Tenant

## 31. Scenario

Another tenant may own:

``` text
30%
```

of vectors.

Measure separately.

------------------------------------------------------------------------

# Part 30 --- Hot Tenant

## 32. Traffic Skew

Simulate one tenant generating disproportionate QPS.

Observe:

``` text
P99 for hot tenant
P99 for normal tenants
CPU
fairness
```

------------------------------------------------------------------------

# Part 31 --- Metadata Index Cost

## 33. Include

Hybrid vector queries may require:

``` text
TAG
NUMERIC
TEXT
```

indexes.

Include their memory and write cost in the capacity model.

------------------------------------------------------------------------

# Part 32 --- Hybrid Search Performance

## 34. Compare

``` text
vector only
vector + TAG
vector + numeric
TEXT + vector
```

Measure:

``` text
quality
P99
CPU
memory
```

------------------------------------------------------------------------

# Part 33 --- Query Payload

## 35. Network

A query vector itself has size.

For FLOAT32:

``` text
query bytes ≈ dimension × 4
```

At high QPS and high dimensions, query-vector traffic is measurable.

At 768 dimensions and 2,000 queries/s, binary vectors alone contribute 6,144,000 bytes/s (6.144 MB/s) before protocol, TLS, replies or internal traffic.

------------------------------------------------------------------------

# Part 34 --- Result Payload

## 36. Return Less

Do not return full large documents when only:

``` text
id
score
title
```

are needed.

Measure response bytes.

------------------------------------------------------------------------

# Part 35 --- Client Serialization

## 37. Include

Measure client-side:

``` text
vector serialization
response parsing
reranking
```

End-to-end latency can differ from Redis command latency.

------------------------------------------------------------------------

# Part 36 --- End-to-End Retrieval SLO

## 38. Example

A RAG retrieval budget might conceptually be:

``` text
embedding:       40 ms
Redis retrieval: 15 ms
reranking:       30 ms

These are sequential stage budgets. The sum of three measured P99s generally differs from end-to-end P99. Measure the full path per request, including queueing, network time, retries and parsing.

----------------------
retrieval total: 85 ms
```

Use application-specific targets.

------------------------------------------------------------------------

# Part 37 --- Embedding Latency

## 39. Separate

Redis cannot compensate for an embedding service that takes hundreds of
milliseconds.

Measure embedding and Redis stages independently.

------------------------------------------------------------------------

# Part 38 --- Ingestion Throughput

## 40. Record

``` text
documents/sec
chunks/sec
embeddings/sec
Redis writes/sec
indexed vectors/sec
```

The slowest stage controls pipeline throughput.

Normalize units before comparing stages. At five chunks per document, 100 documents/s requires 500 chunks/s. If embedding sustains 400 chunks/s, backlog grows by 100 chunks/s before retries. Measure time from source change to verified retrieval separately from write acknowledgements.

------------------------------------------------------------------------

# Part 39 --- Ingestion Batch Size

## 41. Test

Compare supported application batch sizes.

Measure:

``` text
throughput
P99
memory
network
retry blast radius
```

------------------------------------------------------------------------

# Part 40 --- Query + Ingestion Contention

## 42. Critical

Run:

``` text
steady query workload
+
representative ingestion
```

Measure query P99 before and during ingestion.

------------------------------------------------------------------------

# Part 41 --- Re-Embedding Load

## 43. Migration

Re-embedding can produce sustained write/index pressure.

Test a representative migration rate.

Do not allow migration traffic to consume all query headroom.

------------------------------------------------------------------------

# Part 42 --- Throttled Migration

## 44. Pattern

Use:

``` text
rate limits
batch limits
pause/resume
health gates
```

for large re-embedding jobs.

------------------------------------------------------------------------

# Part 43 --- Index Build Time

## 45. Measure

For a large corpus record:

``` text
start
completion
vectors processed
resource use
query impact
```

This is required for maintenance/migration planning.

------------------------------------------------------------------------

# Part 44 --- Rebuild Time Objective

## 46. Operational Requirement

Define how long rebuilding the vector index/population may take.

If rebuild takes longer than the business recovery tolerance, redesign
the recovery strategy.

------------------------------------------------------------------------

# Part 45 --- Update Workload

## 47. Measure

Some corpora change frequently.

Test:

``` text
insert
update
delete
```

rates separately from read-only query tests.

------------------------------------------------------------------------

# Part 46 --- Delete / Churn

## 48. Corpus Churn

High document churn can affect:

``` text
index maintenance
memory
ingestion load
operational procedures
```

Use representative churn in soak tests.

------------------------------------------------------------------------

# Part 47 --- Memory Fragmentation / Overhead

## 49. Observe

Track real memory behavior over long-running ingestion/update/delete
workloads.

Do not assume a static bytes/vector estimate captures long-term
behavior.

------------------------------------------------------------------------

# Part 48 --- CPU Distribution

## 50. Per Node

Monitor:

``` text
average CPU
maximum node CPU
shard placement
```

Cluster averages can hide hot nodes.

------------------------------------------------------------------------

# Part 49 --- Network

## 51. Measure

Track:

``` text
query vector ingress
result egress
replication traffic
ingestion traffic
```

Large dimensions plus high QPS can create significant network load.

------------------------------------------------------------------------

# Part 50 --- N-1 Capacity

## 52. Requirement

For an HA service, qualify:

``` text
peak vector workload
+
one approved failure-domain loss
```

according to the service's resilience objective.

------------------------------------------------------------------------

# Part 51 --- N-1 Test

## 53. Procedure

In an approved isolated environment, verify healthy replication, placement, quorum, recovery access and capacity to restore the baseline. Record normal peak-load metrics. Use the approved platform runbook to simulate one specified failure domain. Stop additional fault injection immediately on a safety breach. Restore topology, verify replication and repeat known queries, including negative access checks. Compare degraded and recovered intervals separately against their agreed targets.

------------------------------------------------------------------------

# Part 52 --- Failover Under Load

## 54. Measure

During failover:

``` text
error burst
P99 spike
client reconnect
retry amplification
recovery time
```

------------------------------------------------------------------------

# Part 53 --- Post-Failover Recovery

## 55. Continue Testing

Do not stop when queries begin succeeding.

Observe:

``` text
replication recovery
resource normalization
client connection stabilization
P99 normalization
```

------------------------------------------------------------------------

# Part 54 --- Soak Test

## 56. Purpose

Run representative query and ingestion workloads for an extended period.

Detect:

``` text
memory drift
connection leaks
index growth
backlog growth
latency drift
periodic-job interaction
```

------------------------------------------------------------------------

# Part 55 --- Burst Test

## 57. Example

``` text
normal = 500 vector QPS
burst = 1500 vector QPS for 60 seconds
```

Measure:

``` text
P99
errors
CPU
recovery time
```

------------------------------------------------------------------------

# Part 56 --- Quality Under Load

## 58. Validate

Do not measure recall only at idle.

Sample retrieval quality under representative load and after operational
events.

Correctness should not silently change.

For a changing corpus, evaluate against a consistent snapshot or versioned reference at the same ingestion checkpoint. Track stale or missing writes separately. A timeout or partial result cannot count as an ordinary successful quality sample.

------------------------------------------------------------------------

# Part 57 --- Regression Suite

## 59. Run After

``` text
Redis upgrade
client upgrade
embedding model change
index parameter change
node-type change
topology change
```

------------------------------------------------------------------------

# Part 58 --- Regression Inputs

## 60. Pin

Keep:

``` text
evaluation queries
ground truth
corpus snapshot/version
model version
index config
load profile
```

so runs can be compared.

------------------------------------------------------------------------

# Part 59 --- Regression Thresholds

## 61. Example

Define approved tolerances such as:

``` text
recall must not fall below target
P99 must remain below SLO
memory increase must be understood
error rate must remain below threshold
```

Use organization-approved numbers.

------------------------------------------------------------------------

# Part 60 --- Cost per Query

## 62. Capacity Economics

Estimate infrastructure cost relative to:

``` text
vector QPS
vector count
quality target
```

This helps compare:

``` text
higher-memory index
more nodes
different dimension/model
different retrieval architecture
```

------------------------------------------------------------------------

# Part 61 --- Dimension Tradeoff

## 63. Model Choice

Higher dimension often increases raw vector memory and network size.

Do not reduce dimensions arbitrarily.

Compare embedding models on:

``` text
quality
memory
latency
cost
```

------------------------------------------------------------------------

# Part 62 --- Corpus Reduction

## 64. Better Data

Capacity can sometimes be improved by removing:

``` text
duplicate chunks
obsolete content
unauthorized content
low-value content
```

rather than only scaling hardware.

------------------------------------------------------------------------

# Part 63 --- Duplicate Detection

## 65. Ingestion

Track deterministic source/chunk identity to avoid accidental duplicate
vectors.

Duplicates waste memory and can degrade retrieval diversity.

------------------------------------------------------------------------

# Part 64 --- Retention

## 66. Define

Specify when vectors are removed after:

``` text
source deletion
expiration
document replacement
tenant offboarding
```

------------------------------------------------------------------------

# Part 65 --- Capacity Forecast

## 67. Example

Record:

``` text
current vectors
vectors/day
deletions/day
net growth/day
bytes/vector measured
months of headroom
```

------------------------------------------------------------------------

# Part 66 --- Forecast Formula

## 68. Approximation

Use `future vectors = current vectors + days × (daily additions − daily removals)`. Count chunks after deduplication. A replacement that removes its old chunk has zero net growth but still consumes ingestion capacity.

Using section 8’s illustrative slope, ten million vectors with 30,000 additions and 10,000 removals per day reach 11.8 million in 90 days. The variable primary footprint becomes 88.5 GB decimal. With one full replica it becomes 177 GB. Reserving 25% of provisioned capacity for free space gives `177 / 0.75 = 236 GB` for that variable component alone. This example excludes fixed baselines, migration peaks and host overhead. Add applicable costs before applying the final reserve and test node placement.

------------------------------------------------------------------------

# Part 67 --- Capacity Trigger

## 69. Operational

Define review/scale triggers before hard resource limits.

Examples:

``` text
memory headroom
forecasted exhaustion date
P99 trend
CPU headroom
index-build headroom
N-1 failure
```

------------------------------------------------------------------------

# Part 68 --- Stop Conditions

## 70. Benchmark Safety

Before a test define conditions such as:

``` text
P99 exceeds safety limit
error rate exceeds limit
memory headroom too low
CPU sustained unsafe
replication unhealthy
query quality unexpected
```

Set numeric thresholds, observation windows and a hard duration cap before starting. Stop immediately on unauthorized results, unexpected eviction or loss of replication outside the approved fault. Halt the generator, pause ingestion, restore approved topology and verify the baseline before resuming. If a safety limit intervenes first, report the highest tested passing rate and leave saturation unknown.

------------------------------------------------------------------------

# Part 69 --- Test Evidence

## 71. Store

``` text
test ID
date
Redis version
topology
node type
vector count
dimension
algorithm
parameters
K
filters
concurrency
ingestion rate
model version
corpus version
```

------------------------------------------------------------------------

# Part 70 --- Result Table

## 72. Example

Illustrative 60-second measurement after warm-up, with one attempt per request and no dropped arrivals. Count requests by arrival window and wait for all outcomes.

| Offered QPS | K | Scheduled | Successful | Timeouts | Other errors | Successful QPS | Failure rate |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 10 | 30,000 | 29,940 | 45 | 15 | 499 | 0.20% |

Divide successful requests by 60 seconds and failed requests by scheduled requests. At a 0.1% failure ceiling this run fails even if successful requests meet latency and recall targets. Attach percentile histograms, recall by class, peak per-node resources and ingestion lag to the same run ID.

------------------------------------------------------------------------

# Part 71 --- Failure Scenario 1

## 73. Excessive K

Increase K beyond normal production use.

Expected:

``` text
higher work
larger responses
potential P99 increase
```

Validate API guardrails.

------------------------------------------------------------------------

# Part 72 --- Failure Scenario 2

## 74. Query Concurrency Saturation

Increase concurrency until the predefined stop condition.

Identify the saturation knee.

------------------------------------------------------------------------

# Part 73 --- Failure Scenario 3

## 75. Low-Selectivity Filter

Run a broad metadata filter.

Compare against a selective filter.

------------------------------------------------------------------------

# Part 74 --- Failure Scenario 4

## 76. Hot Tenant

Send disproportionate QPS for one tenant.

Measure impact on other tenants.

------------------------------------------------------------------------

# Part 75 --- Failure Scenario 5

## 77. Ingestion Spike

Increase vector ingestion while maintaining query load.

Validate query SLO protection.

------------------------------------------------------------------------

# Part 76 --- Failure Scenario 6

## 78. Re-Embedding Pressure

Build a second synthetic vector generation/index.

Validate memory and CPU stop conditions.

------------------------------------------------------------------------

# Part 77 --- Failure Scenario 7

## 79. Memory Headroom Loss

Increase synthetic corpus only to the approved lab threshold.

Validate alerts and capacity gates.

------------------------------------------------------------------------

# Part 78 --- Failure Scenario 8

## 80. N-1

Remove approved capacity under vector load.

Validate degraded-state SLO.

------------------------------------------------------------------------

# Part 79 --- Failure Scenario 9

## 81. Failover

Trigger approved failover under query load.

Measure client and service recovery.

------------------------------------------------------------------------

# Part 80 --- Failure Scenario 10

## 82. Long Soak

Run mixed query/ingestion/churn long enough to detect drift.

------------------------------------------------------------------------

# Part 81 --- Troubleshooting Matrix

## 83. Common Problems

| Symptom | Investigate |
| --- | --- |
| high P99 | K, concurrency, search effort, CPU, filters |
| low recall | model, metric, algorithm tuning, corpus |
| memory higher than model | HNSW/index overhead, metadata, replicas |
| query slows during ingestion | CPU/memory/network contention |
| one tenant hurts others | traffic skew, isolation, limits |
| rebuild takes too long | corpus size, build settings, resources |
| failover misses SLO | N-1 capacity, client reconnect |
| soak memory grows | churn, fragmentation, duplicate vectors |
| benchmark differs from prod | workload/model/filter distribution |
| quality regressed | corpus/model/preprocessing/index change |

------------------------------------------------------------------------

# Part 82 --- Runbook 1: Vector Capacity Baseline

## 84. Procedure

``` text
1. record vector contract.
2. load representative corpus.
3. measure source memory.
4. build vector index.
5. measure index memory.
6. measure metadata indexes.
7. calculate bytes/vector.
8. record replication/headroom.
```

------------------------------------------------------------------------

# Part 83 --- Runbook 2: Recall-Latency Qualification

## 85. Procedure

``` text
1. freeze evaluation corpus.
2. establish ground truth.
3. run candidate tuning.
4. calculate recall.
5. measure P99.
6. measure CPU/memory.
7. repeat across configurations.
8. choose configuration meeting both gates.
```

------------------------------------------------------------------------

# Part 84 --- Runbook 3: Query Saturation

## 86. Procedure

``` text
1. warm system.
2. start low concurrency.
3. increase in steps.
4. record throughput/P99.
5. record max CPU.
6. stop at safety gate.
7. identify saturation knee.
8. define safe operating envelope.
```

------------------------------------------------------------------------

# Part 85 --- Runbook 4: Ingestion Contention

## 87. Procedure

``` text
1. establish query baseline.
2. start representative ingestion.
3. measure query P99.
4. measure ingestion throughput.
5. inspect CPU/memory/network.
6. throttle ingestion if needed.
7. repeat.
8. define production ingestion limit.
```

------------------------------------------------------------------------

# Part 86 --- Runbook 5: Hot Tenant

## 88. Procedure

``` text
1. establish balanced baseline.
2. increase one tenant's QPS.
3. measure tenant-specific P99.
4. measure other tenants.
5. inspect resources.
6. apply rate/isolation controls.
7. retest.
8. document limits.
```

------------------------------------------------------------------------

# Part 87 --- Runbook 6: N-1 Vector Test

## 89. Procedure

``` text
1. confirm approvals.
2. run peak representative load.
3. record quality/performance.
4. remove approved capacity.
5. measure degraded state.
6. measure recovery.
7. restore topology.
8. validate healthy baseline.
```

------------------------------------------------------------------------

# Part 88 --- Runbook 7: Re-Embedding Capacity

## 90. Procedure

``` text
1. estimate second-generation footprint.
2. validate available headroom.
3. start throttled re-embedding.
4. monitor query SLO.
5. monitor memory/CPU.
6. pause at safety gate.
7. validate new index.
8. cut over only after acceptance.
```

------------------------------------------------------------------------

# Part 89 --- Runbook 8: Vector Performance Regression

## 91. Procedure

``` text
1. identify changed component.
2. restore fixed corpus/query set.
3. reproduce previous config.
4. run baseline.
5. run changed config.
6. compare recall/P99/resources.
7. repeat to confirm.
8. accept, tune, or rollback.
```

------------------------------------------------------------------------

# Part 90 --- Capacity Worksheet

## 92. Record

``` text
Vector count:
Daily growth:
Retention:
Dimension:
Bytes/element:
Raw vector bytes:
Measured source bytes:
Measured vector-index bytes:
Metadata-index bytes:
Replication factor:
Temporary migration overhead:
Required headroom:
Projected exhaustion date:
```

------------------------------------------------------------------------

# Part 91 --- Performance Worksheet

## 93. Record

``` text
Query class:
Algorithm:
Parameters:
K:
Filter:
Selectivity:
Concurrency:
QPS:
P50:
P95:
P99:
Recall:
Max CPU:
Network:
Errors:
```

------------------------------------------------------------------------

# Part 92 --- Quality Worksheet

## 94. Record

``` text
Evaluation set version:
Corpus version:
Embedding model:
Preprocessing version:
Distance metric:
Ground-truth method:
Recall@K:
MRR/NDCG if used:
Human evaluation:
Known failure cases:
```

------------------------------------------------------------------------

# Part 93 --- Vector SLO

## 95. Multi-Dimensional

A useful SLO set may include:

``` text
availability
P99 latency
error rate
retrieval-quality floor
ingestion freshness
```

Example structure:

``` text
P99 retrieval < approved target
recall@10 >= approved target
ingestion lag < approved target
```

Choose values from business requirements and measured capability.

------------------------------------------------------------------------

# Part 94 --- Alerting

## 96. Consider

Alert on meaningful symptoms such as:

``` text
P99 breach
error-rate breach
memory headroom
CPU saturation
ingestion lag
indexing failure
unexpected vector-count growth
```

Retrieval quality is usually better evaluated through controlled
continuous/offline tests than raw infrastructure alerts alone.

------------------------------------------------------------------------

# Part 95 --- Go-Live Gate

## 97. Require

``` text
quality PASS
latency PASS
throughput PASS
memory PASS
growth PASS
N-1 PASS
failover PASS
ingestion PASS
soak PASS
security PASS
recovery PASS
```

Record each gate as pending, passed or failed with the measurement window, target, result, owner and evidence link. The list above describes required outcomes. An untested gate stays pending.

------------------------------------------------------------------------

# Part 96 --- Production Acceptance

## 98. Capacity

-   [ ] raw vector memory calculated.
-   [ ] source memory measured.
-   [ ] vector-index memory measured.
-   [ ] metadata-index memory measured.
-   [ ] replication included.
-   [ ] migration/rebuild overhead included.
-   [ ] headroom defined.
-   [ ] growth forecast completed.

## 99. Quality

-   [ ] evaluation corpus versioned.
-   [ ] ground truth defined.
-   [ ] recall measured.
-   [ ] hard queries included.
-   [ ] metadata-filter quality tested.
-   [ ] model/preprocessing versions pinned.
-   [ ] regression threshold defined.

## 100. Performance

-   [ ] FLAT/reference baseline tested where practical.
-   [ ] HNSW configuration benchmarked.
-   [ ] recall-latency curve produced.
-   [ ] K scaling tested.
-   [ ] concurrency tested.
-   [ ] saturation knee identified.
-   [ ] filter selectivity tested.
-   [ ] hybrid queries tested where used.
-   [ ] client/end-to-end latency measured.

## 101. Operations

-   [ ] ingestion throughput tested.
-   [ ] query + ingestion tested.
-   [ ] re-embedding load tested.
-   [ ] index build/rebuild timed.
-   [ ] N-1 tested.
-   [ ] failover tested.
-   [ ] soak completed.
-   [ ] burst completed.
-   [ ] regression suite stored.
-   [ ] stop conditions documented.

------------------------------------------------------------------------

# 102. Knowledge Validation

1.  Why must vector performance and retrieval quality be measured
    together?
2.  What inputs belong in a vector workload contract?
3.  How do you estimate raw FLOAT32 vector memory?
4.  Why is raw vector size insufficient for capacity planning?
5.  Why should real index overhead be measured?
6.  Why include replication in physical capacity?
7.  Why can re-embedding require large temporary headroom?
8.  What is ground truth?
9.  Why include hard queries in an evaluation set?
10. What is recall@K?
11. Why create recall-latency curves?
12. What can FLAT provide during evaluation?
13. What should be measured for HNSW?
14. Why does runtime search effort matter?
15. Why test multiple K values?
16. What is the saturation knee?
17. Why test filter selectivity?
18. Why test actual tenant distributions?
19. What is a hot-tenant test?
20. Why include metadata indexes in capacity?
21. Why measure query-vector network traffic?
22. Why measure client serialization?
23. Why separate embedding latency from Redis latency?
24. Why test ingestion and query traffic together?
25. Why throttle re-embedding?
26. What is N-1 vector capacity?
27. Why continue measuring after failover?
28. What can a soak test reveal?
29. Why pin corpus/model/config for regression tests?
30. What gates should pass before go-live?

------------------------------------------------------------------------

# 103. Hands-On Acceptance Checklist

-   [ ] Documented workload contract.
-   [ ] Calculated raw vector bytes.
-   [ ] Loaded representative synthetic corpus.
-   [ ] Measured source memory.
-   [ ] Measured vector-index memory.
-   [ ] Calculated empirical bytes/vector.
-   [ ] Included metadata indexes.
-   [ ] Included replication/headroom.
-   [ ] Created evaluation query set.
-   [ ] Established reference/ground truth.
-   [ ] Measured recall.
-   [ ] Measured P50/P95/P99.
-   [ ] Built recall-latency comparison.
-   [ ] Tested FLAT/reference behavior where practical.
-   [ ] Tested HNSW configurations.
-   [ ] Tested K scaling.
-   [ ] Tested concurrency scaling.
-   [ ] Identified saturation knee.
-   [ ] Tested filter selectivity.
-   [ ] Tested small/large tenant filters.
-   [ ] Tested hot tenant.
-   [ ] Tested hybrid queries where used.
-   [ ] Measured query/result payload.
-   [ ] Measured end-to-end retrieval.
-   [ ] Measured ingestion throughput.
-   [ ] Tested query + ingestion contention.
-   [ ] Tested re-embedding load.
-   [ ] Timed index build/rebuild.
-   [ ] Tested N-1.
-   [ ] Tested failover under vector load.
-   [ ] Completed soak/burst tests.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed go-live gate.

------------------------------------------------------------------------

# 104. Cleanup

Stop load and ingestion, remove fault rules and restore the approved topology. Verify quorum, replica health, placement, memory reserve and known-query results. Retain sanitized run evidence.

Reconfirm database identity and exclusive ownership against the section 4 log. Verify each physical index with `FT.INFO`, including prefix, schema and dependencies. For each confirmed disposable index, use `FT.DROPINDEX` with its exact name and omit `DD` to preserve source keys. Verify removal. Use `UNLINK` individually only for unchanged, run-owned keys from the manifest. Stop on ownership uncertainty or an unexpected reply. Remove temporary credentials, generators and test alerts. Confirm the original baseline again.

------------------------------------------------------------------------

# 105. Key Takeaways

1.  Vector capacity is multidimensional.
2.  Retrieval quality and system performance must be qualified together.
3.  Raw vector bytes are only one part of memory consumption.
4.  Measure actual index overhead with representative data.
5.  Replication and temporary migration capacity belong in sizing.
6.  Maintain operational headroom below saturation.
7.  Use ground truth to evaluate approximate search.
8.  Include difficult and filtered queries in quality evaluation.
9.  Recall-latency curves are more useful than isolated tuning results.
10. HNSW tuning affects recall, latency, CPU, memory, and build
    behavior.
11. Production K distribution should be reflected in tests.
12. Concurrency tests should identify the saturation knee.
13. Metadata-filter selectivity can materially affect performance.
14. Multi-tenant systems require tenant-distribution and hot-tenant
    tests.
15. Metadata indexes add memory and write cost.
16. Query and result network payloads matter at scale.
17. End-to-end retrieval includes embedding, Redis, parsing, and
    optional reranking.
18. Ingestion and query traffic must be tested together.
19. Re-embedding should be throttled and capacity-gated.
20. Index build/rebuild time is an operational requirement.
21. N-1 and failover tests belong in vector qualification.
22. Soak tests reveal drift that short benchmarks miss.
23. Regression tests require fixed corpus, model, query set, and
    configuration metadata.
24. Vector SLOs should include both performance and quality where
    appropriate.
25. Go-live requires capacity, quality, latency, resilience, ingestion,
    recovery, and security evidence together.

------------------------------------------------------------------------

# 106. References

Verify feature availability, memory accounting and parameter support for the exact deployment.

- [Vector algorithms, tuning and filtering](https://redis.io/docs/latest/develop/ai/search-and-query/vectors/)
- [Vector query examples](https://redis.io/docs/latest/develop/ai/search-and-query/query/vector-search/)
- [FT.INFO](https://redis.io/docs/latest/commands/ft.info/)
- [FT.SEARCH](https://redis.io/docs/latest/commands/ft.search/)
- [FT.DROPINDEX](https://redis.io/docs/latest/commands/ft.dropindex/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Hardware requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 59 — Redis Enterprise Modules / Capabilities Lifecycle & Compatibility Engineering](59-redis-enterprise-modules-capabilities-lifecycle-compatibility-engineering.md)

Chapter 59 will cover Redis capability inventory, module/feature
dependencies, version compatibility, client compatibility, feature
enablement, upgrade impact, persistence/backup implications, migration
readiness, deprecation management, testing matrices, operational
governance, failure scenarios, troubleshooting, runbooks, and production
acceptance.
