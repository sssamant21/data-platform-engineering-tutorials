# Chapter 031 Lab — B-tree and Other Index Types: Operational Tradeoffs

**Target:** Chapter 004 disposable PostgreSQL 18 primary, ops_lab, port 55432. Run from the repository root as the non-root lab OS owner. Prerequisites: psql 18, Python 3 on the Linux lab host, Chapters 027–030.

**Scope:** 50,000 synthetic rows in a dedicated schema. No extensions, production targets, global settings, resets or cache dropping. Run on an idle, exclusively controlled disposable instance: no other clients modifying the fixture or schema, changing roles, or restarting PostgreSQL. The guards are not a security boundary against a competing privileged session. The controller uses a deliberately conservative exclusive table lock with NOWAIT for index changes and cleanup, not a claim that regular CREATE INDEX requires that lock.

## 1. Establish the fixture

~~~bash
set -euo pipefail
test -n "$PG_LAB_ROOT"
python3 postgresql/scripts/031-index-types-lab.py setup
~~~

The controller reuses the Chapter 012 authenticated-local-primary guard, rejects pre-existing schema/evidence, verifies the PostgreSQL 18 server, captures the database OID and postmaster identity, and tags the schema, table and primary-key index. Setup inserts and analyzes the rows in one transaction. The evidence directory is private to the lab OS user: `$PG_LAB_ROOT/evidence-031`. Each phase records a one-use attempt and a verified receipt only after all checks pass. SQL files are controller internals, not independent commands to run on another database.

The id primary key is already a B-tree and does not cover the tested predicates. event_key repeats 10,000 values; ordered_at follows insertion order; scattered_at permutes the time domain. tags contains a rare element, span contains ten integers, and location is an integer point grid.

## 2. Baseline and known answers

~~~bash
python3 postgresql/scripts/031-index-types-lab.py baseline
~~~

| Predicate shape | Expected rows |
|---|---:|
| event_key = 42 | 5 |
| event_key in [42, 92) | 250 |
| tags contains 'rare' | 50 |
| span contains 4242 | 10 |
| location in closed box (10,10)–(12,12) | 9 |
| ordered_at in the 100-second half-open window | 100 |
| scattered_at in the same window | 100 |

Before measurements, the controller verifies the complete 50,000-row fixture pattern and these counts using an aggregate. Plans run under lab_app in bounded read-only transactions, with parallel workers disabled, fixed work_mem, JIT off, normal scan paths enabled and per-node timing off. The actual root row count must match its expected count with one root loop. Raw JSON plans and summaries are retained.

## 3. Isolate B-tree and Hash candidates

~~~bash
python3 postgresql/scripts/031-index-types-lab.py btree
python3 postgresql/scripts/031-index-types-lab.py hash
~~~

Each phase captures equality and range predicates. The B-tree candidate is removed in the guarded transaction that creates the Hash candidate; the primary key remains. Hash supports equality, not the range predicate, but an equality plan need not select Hash. Compare sizes and the same predicate before/after; do not infer superiority from one execution.

## 4. Specialized index methods

~~~bash
python3 postgresql/scripts/031-index-types-lab.py specialized
~~~

Hash is removed and GIN array_ops, GiST range_ops and SP-GiST quad_point_ops are created for the three corresponding predicates. Check actual rows, scan types, chosen index, rechecks and exact/lossy heap blocks where emitted. The inventory and catalog guard verify each intended access method, operator class, key, validity and readiness. This is not a benchmark ranking the three methods against each other.

## 5. BRIN and physical layout

~~~bash
python3 postgresql/scripts/031-index-types-lab.py brin
~~~

Create separate timestamp_minmax_ops BRIN indexes with pages_per_range=16; the three specialized indexes remain. Compare each timestamp predicate to its own baseline. The inventory records observed pg_stats.correlation (not an imposed target), per-index main-fork bytes, heap main-fork bytes and all-index bytes including other forks. The ordered column is expected to be more correlated, but neither the correlation value nor plan choice is a pass/fail target.

The optional diagnostic discourages sequential scans for the scattered timestamp predicate only:

~~~bash
python3 postgresql/scripts/031-index-types-lab.py diagnostic
~~~

Keep its evidence separate. Disabling sequential scans discourages rather than prohibits them. Even if the planner chooses a BRIN path, the diagnostic cannot establish that such a path improves production performance.

## 6. Interpret and record results

Inspect the private evidence directory after each successful phase:

- `*-phase-attempt.json` and `*-verified.json` identify phase, source, tag and verified catalog.
- `*-truth.stdout` records fixture/predicate counts and `*-inventory.stdout` captures methods, classes, sizes and correlation; one initial guard result precedes JSON.
- Plan `*.stdout` preserves EXPLAIN JSON after its guard line; `*-summary.json` captures root and node evidence, index names and optional recheck/search counts. Per-operation attempt/result files retain exit status and output hashes; timeout results are not verified successes.

Build a decision matrix per predicate with baseline and candidate plans, expected/actual rows, access path, buffers, elapsed server execution time, storage and rechecks. Record the actual chosen scan even when it is sequential. Shared buffer reads can be satisfied by OS cache; don't sum inclusive node buffers. Cache warming, sampled statistics and the small dataset prevent generalizing timings. Root row counts do not prove equality of every returned ID. Repeat representative tests for latency, WAL, write cost, vacuum/pending-list work, concurrent builds and recovery outside this fixture before production acceptance.

## 7. Guarded cleanup

After successful BRIN (and optional diagnostic, if started):

~~~bash
python3 postgresql/scripts/031-index-types-lab.py cleanup
~~~

The controller verifies the previously recorded catalog and server identity, obtains an exclusive NOWAIT table lock, checks the catalog again, drops only the expected secondary indexes, table and schema in a transaction (no CASCADE), and checks namespace absence. It retains all evidence.

If any phase fails, times out, or lacks a verified receipt, stop. Inspect the attempt files, local server logs and fixture state with the lab owner; no automatic retry, forced cleanup, or uncertain object deletion. Use the Chapter 004 disposable-instance teardown if the fixture is no longer trustworthy and a reviewed teardown is appropriate. Do not remove evidence to make a failed attempt appear clean.

## Acceptance

- All required phase receipts and the cleanup receipt exist for the same verified source/tag.
- Fixture counts, index definitions and state, size/correlation observations and actual plan row counts pass their checks.
- The decision matrix distinguishes observed evidence, optional diagnostics and untested production claims.

**Execution status:** offline controller and structural review only. PostgreSQL 18 runtime evidence has not been collected.

[Back to Chapter 031](../chapters/031-b-tree-and-other-index-types-operational-tradeoffs.md)

[Return to Chapter 031](../chapters/031-b-tree-and-other-index-types-operational-tradeoffs.md) · [Course index](../README.md)
