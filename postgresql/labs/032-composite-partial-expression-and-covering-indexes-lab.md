# Chapter 032 — Hands-on DBRE/SRE Index Design Lab

**Goal** — Use the same queries to compare four B-tree designs. Explain which indexes are eligible, which ones the planner chooses, and what each choice costs.

## Run the experiment

Use the Chapter 004 disposable PostgreSQL 18 primary on the Linux lab host, with psql 18, Python 3 and the non-root lab owner’s PG_LAB_ROOT. From the repository root run the following command.

~~~bash
python3 postgresql/scripts/032-index-design.py
~~~

The runner checks the primary, database, role, server start and lab directory. It uses lab_admin on ops_lab at 127.0.0.1 port 55432. All three SQL files run in order in one psql connection. The table and indexes are temporary and private to that session. Running the files as separate commands loses the fixture. VACUUM runs outside an explicit transaction. Keep this exercise off production systems.

The runner prints a private directory for each attempt. Review run.stdout, run.stderr and, after successful checks, verified.json. A timeout or failed check leaves the run unverified. Inspect the diagnostics and confirm the session has ended before repeating. PostgreSQL removes temporary objects at session end. No manual schema removal is needed.

## Establish the expected results

The fixture inserts 100,000 rows one minute apart in UTC. Each group of 100 rows contains every tenant once. Every twentieth group is open, so **each tenant has 50 open and 950 closed orders**. The truth record includes total rows, tenants meeting both count checks, tenant 7 rows from February 1 onward, raw and folded email matches, and heap main-fork bytes. Expect the first five values to be 100000, 100, 553, 0 and 50.

## Read the 15 captured plans

| Evidence labels | What to compare |
|---|---|
| baseline, composite | Same tenant/time query. Of 553 matches, LIMIT returns 20. Check whether the sort disappears and how much work the scan performs. |
| time_only | Last 20 minutes without tenant equality. Look for repeated searches or a sequential scan. A particular skip scan strategy is optional. |
| open_before, literal_open, literal_closed | Compare the open query before and after the partial index. Closed orders cannot be served by the open-only index. Each query returns 20. |
| custom, generic | Execute the same prepared statement with tenant 1 and open status under both plan modes. The generic plan must work for arbitrary statuses. Compare the index name and filter. Both return 20. |
| raw_email, lower_before, lower_after | The raw lowercase literal matches zero mixed-case addresses. Both folded queries return 50 IDs. Compare the two folded plans for performance. ANALYZE also refreshes estimates. |
| narrow, cover, vacuumed | The covering index replaces the narrow one. Compare identical 20-row queries before and after replacement and again after VACUUM. Record Heap Fetches only when reported. |
| extra_id | Request the same 20 rows with an extra column absent from the covering index. Explain how PostgreSQL obtains that value. |

## Make a recommendation

Read initial, narrow_inventory and final_inventory. Each index record contains main-fork bytes, valid/ready/live flags, key count, total attribute count and the SQL definition. Verify the predicate, key direction, lower expression and INCLUDE list against the [investigation SQL](sql/032-investigate.sql). The runner checks names, flags, sizes and attribute counts. Review the definitions yourself.

Record each paired query’s scan type, chosen index, estimated and actual rows, local blocks hit/read, execution time, heap fetches if present and index size. Local blocks cover temporary relations. Temp blocks describe executor scratch work such as sort spills. Avoid summing inclusive parent and child counts. A missing index-only scan is a valid observation. Row counts alone cannot prove every returned ID is correct.

The cleanup marker must confirm that the temporary table disappeared. The runner checks this before writing verified.json. Repeat full runs to assess variability and identify cache effects. Temporary relations use local buffers and require manual maintenance. Evaluate permanent-table WAL, shared buffers, autovacuum, concurrent writes, replication impact and deployment locks separately before approving a production change.

**Status** — Offline review only. Live PostgreSQL 18 execution remains pending.

[Return to Chapter 032](../chapters/032-composite-partial-expression-and-covering-indexes.md)

[Return to Chapter 032](../chapters/032-composite-partial-expression-and-covering-indexes.md) · [Course index](../README.md)
