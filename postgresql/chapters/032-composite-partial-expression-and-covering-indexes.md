# Chapter 032 — Composite, Partial, Expression and Covering Indexes

**Audience:** DBRE and SRE only. **Baseline:** PostgreSQL 18. **Outcome:** design and verify targeted B-tree indexes while controlling write, storage and deployment risk.

## 1. Start with workload evidence

Capture representative SQL, bind values, predicate selectivity, ORDER BY, LIMIT, write frequency, current plans, buffer activity and service objectives. Inspect existing indexes and constraints before proposing a new one. Chapter 031 covers access-method selection; this chapter covers B-tree key and predicate design.

These snippets target the Chapter 032 temporary table explicitly. They require the session that created `pg_temp.ch032_orders` and will fail in a fresh connection. The linked runner creates its own indexes and closes that session. Use its recorded plans for the exercise. For a separate comparison, start each design from the same baseline or record which competing indexes already exist.

## 2. Composite indexes

A composite index on `(tenant_id, created_at DESC)` can serve tenant equality plus time-range filtering and compatible ordering:

```sql
CREATE INDEX orders_tenant_created_idx
ON pg_temp.ch032_orders (tenant_id, created_at DESC);
```

Leading-column constraints generally narrow the scanned range most effectively. PostgreSQL 18 can sometimes use skip scan when a leading column is unconstrained, but its value depends on distinct counts and planner cost. Do not claim that a missing leading predicate makes every composite index unusable. Evaluate equality, range and ordering together. Avoid redundant indexes until read/write costs have been measured.

For a tenant fixed by equality, a backward scan of an all-ascending B-tree can also return the newest rows first. Explicit mixed directions matter when scanning across tenants with `ORDER BY tenant_id ASC, created_at DESC`. A single backward scan reverses both directions. With tied timestamps, add a stable tie-breaker such as `id DESC` to the ordering and consider it as a trailing key for deterministic pagination.

For a time-only predicate, skip scan can perform repeated searches for different tenant keys. Few distinct tenants and a selective time window make skipping large portions of the index more attractive. Inspect the selected path, index conditions, searches and buffers. Multiple searches alone cannot identify the optimization conclusively.

## 3. Partial indexes

A partial index stores only rows satisfying a fixed predicate:

```sql
CREATE INDEX orders_open_tenant_created_idx
ON pg_temp.ch032_orders (tenant_id, created_at DESC)
WHERE status = 'open';
```

The planner must establish that the query predicate implies the index predicate. A generic prepared plan for `status = $1` cannot assume the parameter always equals `'open'`. Test representative custom and generic plans and application SQL. Partial indexes are not a replacement for partitioning and do not automatically accelerate queries that lack their predicate.

The distinction is which value must be known during planning. A generic plan for `tenant_id = $1 AND status = 'open'` can still use the partial index because the status is fixed. With `tenant_id = $1 AND status = $2`, a custom plan can consider it for an open order. Eligibility still leaves a cost decision. Rows crossing the open/closed boundary change index membership, so include status transitions in write tests.

## 4. Expression indexes

An expression index supports predicates written in a matching form:

```sql
CREATE INDEX orders_lower_email_idx ON pg_temp.ch032_orders ((lower(email)));
SELECT id FROM pg_temp.ch032_orders WHERE lower(email) = 'user1@example.test';
```

Functions and operators in an index expression or partial predicate must be immutable. For example, a moving cutoff based on `now()` cannot be used directly in a partial index predicate. For the email example, normalize the search value consistently and check the collation. The lab uses ASCII data with C collation. Run ANALYZE after building the expression index so the planner can collect expression statistics. Expression computation and maintenance can increase INSERT and non-HOT UPDATE work. Do not use a lowercased email index as a uniqueness guarantee unless it is declared UNIQUE and the business semantics justify it. Review existing constraints before adding one.

## 5. Covering indexes and index-only scans

```sql
CREATE INDEX orders_tenant_created_cover_idx
ON pg_temp.ch032_orders (tenant_id, created_at DESC) INCLUDE (amount);
```

INCLUDE columns are payload, not search keys. B-tree uniqueness applies to key columns, not INCLUDE payload. An index-only scan additionally depends on visibility-map state; a matching covering index does not guarantee zero heap fetches. Inspect `Heap Fetches` in `EXPLAIN (ANALYZE, BUFFERS)`. Wide payload columns increase index size and may exceed tuple-size limits; included columns also prevent B-tree deduplication. Prefer narrow payloads.

For `SELECT tenant_id, created_at, amount` with a tenant filter and time ordering, the covering index contains every requested value. Adding `id` changes that conclusion. A separate primary key does not automatically put its value into secondary B-trees. An index-only scan still visits the heap for tuples on pages without an all-visible bit. VACUUM can mark eligible pages all-visible, and later writes can clear those bits. Record a missing Heap Fetches field as unavailable.

In the PostgreSQL 18.7 lab, the covering plan showed an index-only scan both before and after vacuum. Heap fetches fell from 20 to zero. Adding a projected column missing from the index changed the node to an ordinary index scan. Inspect the node and the heap fetch count together.

## 6. Design and lifecycle matrix

| Design | Read benefit | Principal operational risk |
|---|---|---|
| Composite | Filters and ordering in one access path | Key-order mismatch, write amplification |
| Partial | Smaller targeted index for stable predicate | Planner cannot prove implication |
| Expression | Avoids repeated full scans for computed predicates | Expression upkeep and matching semantics |
| Covering | May reduce heap reads | Index bloat, visibility-dependent heap fetches |

Inspect `pg_indexes`, `pg_index`, `pg_stat_user_indexes`, `pg_relation_size` and `pg_stat_user_tables` with a defined statistics window. A zero scan count alone does not justify dropping an index. Use `CREATE INDEX CONCURRENTLY` for an approved low-blocking rollout when appropriate; it cannot run in a transaction block, may wait for transactions, and failed builds can leave invalid indexes. Inspect validity and dependencies before rollback.

## 7. Hands-on lab

Run [Chapter 032 lab](../labs/032-composite-partial-expression-and-covering-indexes-lab.md). It creates an isolated fixture, captures baseline plans, tests four designs, demonstrates prepared-plan limitations, compares heap fetches and index sizes, and drops its temporary table.

### Acceptance

- Record matching query shape and correct result counts.
- Compare default-planner plans, elapsed time and local buffer activity for the temporary fixture.
- Explain the predicate implication requirement and generic-plan caveat.
- Demonstrate why INCLUDE does not guarantee heap-free access.
- Document storage, write, WAL, locking, rollback and maintenance risks.
- Never treat one synthetic execution as a production performance guarantee.

[PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official PostgreSQL 18 references

- [Multicolumn indexes](https://www.postgresql.org/docs/18/indexes-multicolumn.html)
- [Partial indexes](https://www.postgresql.org/docs/18/indexes-partial.html)
- [Indexes on expressions](https://www.postgresql.org/docs/18/indexes-expressional.html)
- [Index-only scans](https://www.postgresql.org/docs/18/indexes-index-only-scans.html)
- [CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html)
- [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html)

- [Index ordering](https://www.postgresql.org/docs/18/indexes-ordering.html)
- [Prepared plan selection](https://www.postgresql.org/docs/18/sql-prepare.html)
- [Temporary table lifetime](https://www.postgresql.org/docs/18/sql-createtable.html)
- [VACUUM](https://www.postgresql.org/docs/18/sql-vacuum.html)

### Additional primary sources

- [PostgreSQL 18 · pg_relation_size](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_stat_user_indexes, pg_stat_user_tables](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18 · pg_index](https://www.postgresql.org/docs/18/catalog-pg-index.html)
- [PostgreSQL 18 · pg_indexes](https://www.postgresql.org/docs/18/view-pg-indexes.html)

[Previous · 031](031-b-tree-and-other-index-types-operational-tradeoffs.md) · [Course index](../README.md) · [Lab 032](../labs/032-composite-partial-expression-and-covering-indexes-lab.md) · [Next · 033 — Index Build, Reindex and Concurrent Maintenance](033-index-build-reindex-and-concurrent-maintenance.md)
