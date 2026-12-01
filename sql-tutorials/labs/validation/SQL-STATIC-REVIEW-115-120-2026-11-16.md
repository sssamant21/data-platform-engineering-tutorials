# SQL static and expected-output review — Chapters 115–120 (2026-11-16)

**Scope:** Six published 60-minute chapter Markdown files (115–120) and their six companion SQL labs, read from `main`. Source-based targeted inspection only. This is **not** SQL parser validation, independent editorial approval, comprehensive link/anchor checking, cross-engine execution, or actual PostgreSQL 18 runtime validation.

## Targeted results

| Chapter | Source-based checks and calculated expected result | Remaining limits |
|---|---|---|
| 115 — portability | Four synthetic orders; known amounts 3, NULLs 1, sum 120; East 2/1/40, West 2/2/80; both pagination styles return 101–103. Bidirectional `EXCEPT ALL` comparison and scalar guard examined. | PostgreSQL only; no cross-vendor syntax/semantic execution |
| 116 — PostgreSQL features | Five event rows, three latest keys; active 101=30 and 103=40, deleted 102; active total 70; `DISTINCT ON` and `ROW_NUMBER` expected to agree. | No PostgreSQL 18 execution or actual query-plan evidence |
| 117 — MySQL/MariaDB comparison | Four rows, 3 non-NULL amounts, 1 NULL, total 120; lowercased East/West each 60; page 102/103; `NOT IN` with NULL excludes all, `NOT EXISTS` returns 104. | PostgreSQL SQL only; MySQL/MariaDB differences untested |
| 118 — SQL Server/Oracle comparison | Five rows, 4 priced, total 100; East 3/2/45, West 2/2/55; page 203/204; `NOT IN` returns no rows and `NOT EXISTS` returns 205. | T-SQL and Oracle snippets not executed |
| 119 — cloud analytics | Six events, 3 keys, 2 active latest keys (501=55, 503=35), one tombstone (502), active total 90; filtering deletes before ranking incorrectly resurrects 502. | No Snowflake/BigQuery execution or cost measurements |
| 120 — final capstone | Seven deliveries including replayed event 2; six unique events; four latest orders, three active, one tombstone; East 2/70, West 1/30, total 100. | No actual pipeline, CDC durability, or database runtime execution |

## Findings and corrections

- **NAV-117 and NAV-118 — resolved:** Both chapters described already-published successors as “planned”. Updated direct relative links to published Chapters 118 and 119, respectively. Commits: `5c928c7378239d38e99fb64dd5abd2a96757ee27` and `9d63468af6ec555349cc0a7154cc8bb085bf80ed`.
- **QA-115-120-RUNTIME — open:** SQL assertions are authored and calculated, not observed. Database-name and major-version guards alone cannot establish an isolated host; verify container identity and credentials out of band.
- **QA-117-120-PSQL — open operational safeguard:** Labs 117–120 do not embed `\\set ON_ERROR_STOP on`; execute with `psql -X -v ON_ERROR_STOP=1` to fail on SQL errors, after independent disposable-instance verification. No SQL was executed here.
- **QA-115-119-DIALECT — open:** PostgreSQL comparison labs do not validate the named vendor engines. Retain version-scoped cross-engine evidence before certifying portability.

## Coverage and next acceptance gates

**Cumulative targeted SQL static/expected-output review: 120/120** (this six-chapter batch closes the previously reported 114/120). Previously reported targeted structural QA: **120/120**; authored/published: **120/120**. Independent editorial review: **0/120**. Actual isolated PostgreSQL 18 runtime validation: **0/120**.

Next: comprehensive Markdown link/anchor audit for the complete `sql-tutorials/` tree; parser-based PostgreSQL SQL syntax checks (with `psql` metacommands handled separately); independent editorial review; isolated PostgreSQL 18 runtime acceptance with immutable version, container identity, exact commands, logs, expected/observed results and cleanup evidence. Separately test cross-engine dialect examples on disposable vendor instances. Do not modify production systems or use production credentials.

## Refresh — 2026-12-01

Re-read current main chapter/lab pairs and reconciled the historical calculations above. Exact source identities:

| Chapter | Markdown blob | SQL blob |
|---|---|---|
| 115 | [chapter](../../part-12-platforms-capstone/115-portable-sql-versus-vendor-specific-syntax-and-testing.md) `86c2f254085925cd19ee199352f59e187ed207fb` | [lab](../../labs/115-portable-sql-dialect-testing.sql) `de0fdcdc7e17df6654b1e911100e923b872e0440` |
| 116 | [chapter](../../part-12-platforms-capstone/116-postgresql-18-sql-lab-baseline-and-advanced-features.md) `27144e50c865e24f61ff805f84587b674df1d2ef` | [lab](../../labs/116-postgresql-18-baseline-advanced-features.sql) `c3fc69a6447c1b954c97873b07acfa6b6f661bb3` |
| 117 | [chapter](../../part-12-platforms-capstone/117-mysql-and-mariadb-key-syntax-and-behavior-differences.md) `89516543f5c0fdcfa90d4a0232415ffa1e3c8fc0` | [lab](../../labs/117-mysql-mariadb-portability-comparison.sql) `127360536d8e8e2a2cb25652a43ec5ccba90e68b` |
| 118 | [chapter](../../part-12-platforms-capstone/118-sql-server-tsql-and-oracle-sql-key-differences.md) `52dc67dc8ef515ebf341d55669341540800919f8` | [lab](../../labs/118-sql-server-oracle-portability-comparison.sql) `2423255cfaf6efb78f950cded8f76671e43fa9b2` |
| 119 | [chapter](../../part-12-platforms-capstone/119-snowflake-and-bigquery-cloud-analytical-sql-patterns.md) `c730d315b3445a48e5ee2192a51923d9a5d56d0a` | [lab](../../labs/119-snowflake-bigquery-cloud-analytical-patterns.sql) `0c29bb81f46c80d03391e12e582beba60516d09c` |
| 120 | [chapter](../../part-12-platforms-capstone/120-final-capstone-end-to-end-operational-and-analytical-sql-project.md) `80eceff55acfe303d2213bf56d37d3666401f1aa` | [lab](../../labs/120-final-capstone-operational-analytical-sql.sql) `9322bb9585c28cfcc0b94c7887e45b9c26acdf18` |

Additional calculated regression expectations (not execution):

- 115: both pagination implementations match exact positions 1–3 and IDs 101–103; LOWER and ILIKE each match two rows; zero multiset differences.
- 116: equal sequence tie resolves to event 1006 (delete) for 101, and 1002 (update) for 102; both latest-row methods agree; zero differences.
- 117: C-collation exact groups East 1/1/40, West 2/1/60, east 1/1/20; normalized east 2/2/60 and west 2/1/60; page IDs 102/103 with regions east/West; NULL-bearing NOT IN empty, NOT EXISTS 104.
- 118: exact logical positions 3/4 map to 203/204 West; anti-join returns 205 East; zero differences. The exact position test uses ROW_NUMBER while scalar checks exercise OFFSET/FETCH.
- 119: boundary fixture latest event IDs 3/5/6, active 5/6, intentionally wrong prefiltered result 2/5/6, first-day IDs 1/2/3; zero differences. Timestamp ordering is a synthetic contract, not a general CDC guarantee.
- 120: baseline active rows 701/3/55, 703/4/30, 704/6/15; replay scenarios 1 and 2 both retain latest IDs 10/20/30 (801 deleted); conflicting scenario 3 is blocked, with one conflicting event identity (20). No persistent pipeline or concurrency test.

All six labs now embed ON_ERROR_STOP, read-only transaction, local statement/lock/idle timeouts, database and major-version checks, fail-closed assertions and rollback. Historical QA-117-120-PSQL source finding is resolved; retain explicit psql -X -v ON_ERROR_STOP=1 and independently verify disposable host identity. No SQL executed, no parser run, no comprehensive link audit, no independent editorial acceptance, no vendor-engine validation. The 120/120 count is targeted source/expected-output coverage only; QA issue #50 remains open.
