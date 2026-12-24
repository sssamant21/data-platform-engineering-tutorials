# Chapter 039 — Partition pruning, indexes and query performance lab

**Goal** — Separate three questions. Which months were scanned? How did the planner access their rows? Did the estimates or access paths change after ANALYZE and index creation?

## 1. Run in the disposable lab

Use the Chapter 004 Linux lab with PostgreSQL and psql 18, Python 3.11 or later and the non-root lab owner’s PG_LAB_ROOT. Reserve the instance for the experiment. From the repository root run the following command.

~~~bash
python3 postgresql/scripts/039-pruning-lab.py
~~~

The runner verifies the local primary, server start, lab_admin login, ops_lab database, loopback port 55432, statistics tracking and absence of ch039. One session runs [setup](sql/039-setup.sql), [investigation](sql/039-investigate.sql) and [rollback](sql/039-cleanup.sql) in order. The runner enables partition pruning, disables constraint exclusion and parallel query, and fixes UTC locally. The transaction ends with rollback and a schema absence check. No permanent fixture is required.

## 2. Check the distribution

The fixture starts at January 1, 2026 midnight UTC and inserts one event per minute. The tenant is the event ID modulo 100. The first row has ID 1. March is partial.

| Leaf | All events | Tenant 42 |
|---|---:|---:|
| January | 44,640 | 446 |
| February | 40,320 | 404 |
| March | 35,040 | 350 |
| Total | 120,000 | 1,200 |

February includes IDs 44,641 through 84,960. Tenant 42’s first and last event IDs in that interval are 44,642 and 84,942. Counting every hundredth ID gives 404 matches.

## 3. Read the nine plans

| Evidence | Expected rows | Comparison |
|---|---:|---|
| unrefreshed | 404 | February and tenant 42 with primary-key indexes only |
| analyzed | 404 | Same SQL after parent and leaf ANALYZE. Compare estimates. |
| indexed | 404 | Same SQL after adding the tenant/time index. Inspect access paths. |
| february | 40,320 | Time only. A sequential scan of February can be efficient. |
| tenant | 1,200 | Tenant only. All three months must supply rows. |
| latest | 20 | February and tenant 42 with descending order and LIMIT. Inspect sorting and early termination. |
| custom | 40,320 | Prepared February range with a custom plan |
| generic | 40,320 | Same February parameters with a generic plan |
| generic_january | 44,640 | Same prepared statement with January bounds |

Read run.stdout for raw plans and settings. Examine inventory for the physical indexes attached to the parent index, key order, sizes, validity, boundaries and leaf estimates. A matching index can remain unused. The runner accepts sequential, bitmap and ordinary index paths when row counts and executed leaf sets agree.

In the prepared sequence, expect cumulative custom/generic selection counts of 1/0, 1/1 and 1/2. Inspect Subplans Removed, actual loops and relation names alongside those counters. Record an absent field as unavailable. Zero loops can reflect early termination. This fixture checks constant ranges and startup parameters. It does not exercise changing nested-loop parameters.

## 4. Decide and document

Compare planning and execution time, root buffers, estimated versus actual rows, chosen indexes and sorts for each pair. Account for cache warming and the cost of first constructing a generic plan. Separate runs recreate the fixture. These samples cannot establish a latency percentile or a production performance gain.

Recommend one action and describe how to reverse it. Include extra storage, ingest cost, WAL, replication headroom and lock exposure for any proposed index. Explain when a direct time predicate is semantically valid and when the application needs all months.

**Acceptance** — Review run.stderr, the raw evidence and verified.json in the printed private directory. The runner checks routing, leaf index metadata, nine plans, prepared selection counters and rollback. Validate interpretation separately. If the run fails, preserve the evidence, confirm the backend transaction has ended and inspect any unexpected schema before acting.

[Return to Chapter 039](../chapters/039-partition-pruning-indexes-and-query-performance.md)

**Execution status** — Synthetic tests only. Live PostgreSQL 18 measurements remain pending.

[Return to Chapter 039](../chapters/039-partition-pruning-indexes-and-query-performance.md) · [Course index](../README.md)
