# Chapter 031 — B-tree and Other Index Types: Operational Tradeoffs

**Audience:** DBRE and SRE only. **Baseline:** PostgreSQL 18. **Outcome:** select an access method from query semantics and validate its read benefit against storage, writes, maintenance and deployment risk.

## 1. Index selection starts with the operation

An index adds a maintained access path. It does not replace planner statistics or guarantee a faster query. Record the predicate, operator, column type, ordering, result fraction, representative parameters, concurrency and service objective before choosing a method.

Use Chapter 030's investigation process to establish the bottleneck. Adding indexes during a blocking incident can add load and new lock conflicts without addressing the cause.

## 2. Compare the built-in methods

| Method | Starting use case | Important boundary |
|---|---|---|
| B-tree | Equality, ranges and ordered retrieval | Usually the first candidate for sortable scalar values |
| Hash | Equality-only lookup | No range or ordinary ordered retrieval; benchmark against B-tree |
| GIN | Membership/containment over multiple components, such as arrays | Operator class determines supported predicates; update fan-out matters |
| GiST | Range/geometric/domain-specific searches | Semantics, recheck behavior and distance ordering depend on operator class |
| SP-GiST | Partitioned search structures, such as points or prefixes | Data distribution and supported class determine suitability |
| BRIN | Large physically correlated data, often time-ordered ingestion | For min/max classes, range summaries filter candidate blocks; not precise tuple locations |

Extensions can provide other methods/classes, such as bloom, trigram or spatial indexing. Confirm installation, support, backup/restore and upgrade compatibility before adopting them. This lab uses only core PostgreSQL types and methods.

## 3. B-tree as the operational baseline

B-tree is the default CREATE INDEX method and the only built-in method that produces ordinary sorted scalar output for compatible ORDER BY clauses. Test it first for ordinary equality/range workloads. Its order can support compatible ORDER BY and early LIMIT processing. Sorting a large fraction of a table can still favor a sequential scan plus sort.

A primary key normally creates a unique B-tree index; inspect existing definitions before adding another access path. PostgreSQL 18's ordinary UNIQUE indexes use B-tree. GiST-backed exclusion and temporal constraint designs are separate topics; do not treat a GiST search index as interchangeable with a unique scalar key.

Pattern matching is sensitive to expression, operator class and collation. A plain text B-tree is not a universal substring index. Composite, partial, expression and covering designs are developed in Chapter 032; access method choice is only one part of the definition.

## 4. Hash: a narrower contract

Hash stores hash codes for equality lookup. Hash collisions require checking actual values. It supports only single-column indexes and equality, not ranges, uniqueness, ordinary key ordering or index-only scans. Evaluate duplicate distribution and bucket/overflow behavior together with measured size and read/write cost.

Modern PostgreSQL hash indexes are crash-recoverable and WAL-logged; old claims that they cannot survive recovery are not a basis for PostgreSQL 18 decisions. Still validate recovery and replication for the actual platform and workload. A smaller measured index is not automatically the better production choice if future queries need ranges.

## 5. GIN: component lookup and write fan-out

A GIN index maps components to matching rows: array elements, document terms or JSON components depending on its class. A query must use an operator supported by that class. Indexing an entire array with a default B-tree is not the same as indexing array membership. The built-in GIN array_ops class supports array containment (@>), overlap (&&), contained-by (<@) and array equality (=); a scalar = ANY(array_column) predicate is not the same indexable expression. Do not rewrite predicates without checking NULL and empty-array semantics.

Rows containing many distinct components can require substantial maintenance. GIN fastupdate can defer insertion work in a pending list, with cleanup behavior affecting latency. A sufficiently large pending list can trigger cleanup in a foreground insertion; autovacuum and explicit maintenance can also perform cleanup. Monitor and budget that work under representative writes and vacuum activity. Turning fastupdate off leaves existing pending entries in place. If immediate cleanup is necessary, plan a VACUUM of the table or use the targeted [gin_clean_pending_list function](https://www.postgresql.org/docs/18/functions-admin.html) on the reviewed GIN index. The function returns the number of pending-list pages removed. In the [disposable test](../REVIEW-031-040.md), disabling fastupdate left five previously populated pages. Explicit cleanup removed all five. An index built with fastupdate disabled from the outset and no pending entries has nothing to flush. Include the cleanup work in the I/O budget.

JSONB operator-class choice changes the supported queries and size tradeoff. The default jsonb_ops supports key existence (?, ?|, ?&), containment (@>) and JSONPath match operators (@?, @@). jsonb_path_ops supports containment and the JSONPath operators, but not the key-existence operators. Do not choose a class from size alone. Full-text and JSON behavior need their own workload tests.

## 6. GiST and SP-GiST: choose the actual class

These methods supply infrastructure for specialized search strategies. A method name alone does not define supported operators, exactness or distance ordering.

The lab uses GiST range_ops for integer-range containment and SP-GiST's default quad_point_ops class (kd_point_ops is another built-in point class) for a point-in-box predicate. Those are core examples, not a comparison showing one method universally beats the other. Some classes support nearest-neighbor distance searches, which differ from ordinary scalar sorted scans.

Candidate matches can require heap rechecks, depending on the class and plan. Inspect actual plan evidence; a Recheck Cond by itself does not measure false-positive cost. Record rows removed by recheck and exact/lossy heap blocks where reported. Distribution, duplicates and geometric overlap can alter tree effectiveness.

## 7. BRIN: physical correlation is the key hypothesis for min/max

BRIN summarizes consecutive heap block ranges. This chapter uses timestamp_minmax_ops; other BRIN classes, including minmax-multi and bloom, summarize differently. Physical correlation is a useful hypothesis for min/max filtering, not a universal admission rule for every class. A range scan can skip blocks whose summary cannot match, then recheck candidates in retained blocks. Its footprint can be small compared with a tuple-oriented index, but usefulness depends on layout and selectivity.

A time column in append order is a useful starting case. Backfills, updates or interleaved tenants can weaken correlation. A logically increasing timestamp does not prove physical clustering. Inspect scoped pg_stats.correlation and compare actual heap work.

pages_per_range trades summary granularity against index footprint and maintenance. A smaller range can filter more precisely at greater summary cost. Newly extended ranges require summarization; monitor that coverage and define a policy using vacuum, autosummarize or targeted BRIN summarization as appropriate. Unsummarized ranges cannot be excluded using their missing summary. PostgreSQL 18 defaults autosummarize to off; even with it enabled, a full autovacuum request queue can drop a request. Vacuum or the targeted brin_summarize_new_values function can address unsummarized ranges under a reviewed maintenance budget.

The lab compares identical 100-row time windows in physically ordered and scattered columns. If the scattered case chooses a sequential scan, that can be the correct cost decision. A lab-only diagnostic plan may expose how poor summaries behave, but it is not evidence that forcing an index improves production.

## 8. Account for the whole lifecycle

| Cost or risk | Operational evidence |
|---|---|
| Storage | Index bytes, growth, tablespace/free space and rebuild headroom |
| Writes | Representative INSERT/UPDATE/DELETE latency, WAL and replication impact |
| Cache | Heap/index working set and competing traffic |
| Maintenance | Build duration, vacuum work, rechecks and class-specific deferred work |
| Recovery | Restore duration and tested database/extension compatibility |
| Deployment | Lock budget, old transactions, build progress and failure handling |

HOT updates require enough room on the original heap page and no change to columns referenced by non-summarizing indexes. PostgreSQL 18 excludes summarizing indexes (BRIN among built-in methods) from that indexed-column restriction; BRIN summaries may still need maintenance. Validate actual update behavior rather than assuming every extra index has the same cost.

Regular CREATE INDEX blocks writes while building but allows ordinary reads. CONCURRENTLY reduces that write-blocking behavior and performs additional work and waits; it is not lock-free or load-free. It cannot run inside a transaction block. Failed concurrent builds can leave invalid indexes that still consume maintenance work; an invalid concurrently built unique index can continue enforcing uniqueness. Inspect validity/readiness and use a reviewed recovery path.

This lab builds regular indexes only on an isolated fixture. Production rollout requires the workload's lock/I/O budget, progress observation and an explicit rollback. Constraint-backed indexes require dependency review before removal; never remove one based on usage alone.

## 9. Prove benefit without forcing the conclusion

Keep the query, role, settings, data and measurement boundaries comparable. Capture plans before and after with normal scan paths enabled under documented session settings. Compare the same predicate across index phases; do not directly rank different predicate shapes by latency. With Chapter 027 safeguards, compare actual rows, heap/buffer work, execution time, rechecks and plan shape. Buffer reads are not proof of physical storage I/O (the operating system may cache blocks), and inclusive parent/child buffer counts must not be summed. Account for cache warming and repeat representative measurements in a controlled environment.

The planner may favor a sequential scan on a small table or a large result fraction. Validate statistics and predicates before concluding the index is unusable. Disabling sequential scans only discourages that path and is a scoped diagnostic, not a performance acceptance setting.

Usage counters are cumulative and can reset. idx_scan counts index searches, not necessarily one count per query or index scan plan node. A zero idx_scan over an incomplete interval does not prove an index is removable; rare jobs and integrity constraints matter. Record the access method, operator class, definition, owner and constraint role, not only its name.

## 10. Lab and acceptance

The [measured index plans](../REVIEW-031-040.md#chapter-031-plan-comparison) illustrate the effect of physical ordering. The ordered BRIN scan rechecked and removed 380 rows. The diagnostic scattered scan removed 49,900 for the same output count of 100.

Run the [six-method lab](../labs/031-b-tree-and-other-index-types-operational-tradeoffs-lab.md). Produce a decision matrix with baseline/post-index plans, correct row counts, sizes, chosen scan paths, recheck behavior and a write/maintenance test plan.

The lab checks the expected fixture contents, catalog identity, access methods, operator classes, validity, sizes and actual result counts. It does not require a particular chosen plan or claim that count equality is a full result-set comparison. Forced diagnostics are recorded separately. The fixture illustrates supported access paths and physical-layout hypotheses. It does not establish production write amplification, recovery performance or stable latency percentiles. Those remain acceptance work for the target system.

[PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official PostgreSQL 18 references

- [Index types](https://www.postgresql.org/docs/18/indexes-types.html)
- [Index ordering](https://www.postgresql.org/docs/18/indexes-ordering.html)
- [Unique indexes](https://www.postgresql.org/docs/18/indexes-unique.html)
- [CREATE INDEX and concurrent builds](https://www.postgresql.org/docs/18/sql-createindex.html)
- [Hash](https://www.postgresql.org/docs/18/hash-index.html)
- [GIN](https://www.postgresql.org/docs/18/gin.html)
- [GiST](https://www.postgresql.org/docs/18/gist.html)
- [SP-GiST](https://www.postgresql.org/docs/18/spgist.html)
- [BRIN](https://www.postgresql.org/docs/18/brin.html)

- [Heap-only tuples (HOT)](https://www.postgresql.org/docs/18/storage-hot.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Index-only scans](https://www.postgresql.org/docs/18/indexes-index-only-scans.html)

### Additional primary sources

- [PostgreSQL 18 · pg_stats](https://www.postgresql.org/docs/18/view-pg-stats.html)

[Previous · 030](030-production-slowness-investigation-project.md) · [Course index](../README.md) · [Lab 031](../labs/031-b-tree-and-other-index-types-operational-tradeoffs-lab.md) · [Next · 032 — Composite, Partial, Expression and Covering Indexes](032-composite-partial-expression-and-covering-indexes.md)
