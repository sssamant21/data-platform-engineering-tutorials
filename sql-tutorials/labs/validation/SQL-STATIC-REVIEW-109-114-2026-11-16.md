# SQL static review — Chapters 109–114 (2026-11-16)

**Scope:** Six published chapter Markdown files and six matching SQL labs on `main`. This is targeted source inspection and manually calculated expected-output review, **not** parser validation, independent editorial review, full link/anchor audit, or actual PostgreSQL 18 execution.

## Findings by chapter

| Chapter | Static expected-result checks | Boundary |
|---|---|---|
| 109 — Slow-query triage | Six observations; three >= 500 ms; two blocked; one plan-review; exact six-row classifications | Fictional samples; no measured latency, monitoring or actual incident |
| 110 — Incident/recovery decision | Four samples; three slow; two blocked; one plan-review; recovery gates accept drill_a only; source/target each 3 rows and 90.00, with one source-only and one target-only row; closure BLOCK | No real backup restore, failover, lock contention or approved RPO/RTO acceptance |
| 111 — OLTP/OLAP | Five orders; seven order lines; header and line totals 170.00; naive fan-out total 260.00; East 3/95.00, West 2/75.00 | Inline synthetic CTEs, not physical index or workload benchmarking |
| 112 — Star schema | Four facts; three dimension versions; correct revenue 100.00 (Basic 60.00, Premium 40.00); incorrect natural-key join six rows and 170.00; no missing/invalid version matches | Does not create persistent facts, dimensions, keys or SCD enforcement |
| 113 — Incremental CDC | Five delivered events, four distinct, three latest keys, two active keys totaling 80.00, one delete tombstone, zero exact-result differences | Does not test durable offsets, ordering guarantees, retries, actual MERGE or ingestion |
| 114 — Warehouse cost | Four orders, six lines; East and West 100.00 each; correct 200.00; duplicated join 270.00, 70.00 overcount; exact region checks | No warehouse billing, scan-volume, optimizer or cloud-cost measurement |

No arithmetic contradiction identified in these *targeted* calculations. The SQL scripts' version/database guards and `BEGIN READ ONLY` are not proof of independent isolation. Run only with independently verified disposable PostgreSQL 18 credentials and `psql -X -v ON_ERROR_STOP=1`. Chapter 109's SQL does not set `ON_ERROR_STOP` internally, so the CLI flag is mandatory.

## Correction

Chapter 109's navigation still called Chapter 110 “planned” despite publication. Replaced with a relative link to its published successor in commit `09a7baa04127379d80f2c98c3819af8b10b510cd`.

## QA state

- Authored/published: **120/120** (previously reported; no new chapter authored).
- Previously reported targeted structural QA: **120/120**.
- Cumulative targeted SQL source/expected-output review: **114/120 (95%)**.
- Independent editorial review: **0/120**.
- Actually isolated PostgreSQL 18 runtime validated: **0/120**.
- Comprehensive Markdown link/anchor audit and parser-based SQL validation: **pending**.

## Next

Review Chapters **115–120**, then run repository-wide Markdown link/anchor and SQL parser checks. Isolated PostgreSQL 18 runtime acceptance must retain executable commands, version and isolation proof, actual outputs, pass/fail summaries and sanitized evidence. Real DBRE/SRE integration acceptance (monitoring, recovery, physical indexing, privileges and CDC) must be separately scoped and cannot be inferred from these synthetic labs.

## Refreshed source checkpoint — 2026-12-01

The original dated findings above are retained for history; this checkpoint supersedes their fixture counts and safety limitation. Current main chapter/lab blob pairs and manually derived expectations:

| Chapter | Chapter blob | Lab blob | Targeted findings |
|---|---|---|---|
| 109 | c277928d1115876ecb0519eee9986d257b4398f2 | 621bd4d734f912e448ea8257b62678d7cb725192 | Seven samples; four slow; two blocked; one plan review; one investigate; exact classifications match. |
| 110 | c9f5702b0f2d63f0e2a8abdcb4c0347193c7034a | 530d0c94ef9a198b4e9e03d0782967daed196f3a | Five samples; four slow; two blocked; one plan review; one investigate; drill_a accepted, six rejected including NULL checksum; equal 90 totals but two multiset differences block closure. |
| 111 | 1a8077b978fb2a7e7e7d6c9d405181684baebb01 | c6a462730f2f486ae408a05582f85617de3ba020 | Five orders, seven lines, 170 total; East 3/95, West 2/75; naive join 260. |
| 112 | f12d0487a01715e450357261aebcadccfaf3c044 | ac13dd92c499624a83a5be90e97f62ca186e17d6 | Four facts, three versions, Basic 60 and Premium 40; naive business-key join six rows/170; zero invalid or missing version matches. |
| 113 | 2e734fdcce8cf3fef8ec381d2873afb95a198c10 | 68eacc693a76f5e721793a20c58f4640e1a0d76d | Original five deliveries/four unique/three keys/two active/80 total/one tombstone. Extended state preserves key 40 at cursor 100 and key 50 tombstone at 110; key 10 advances to 104, key 20 deleted at 103, key 30 inserted at 102. Zero expected-state and replay differences; one conflicting event ID; three blocked gate scenarios. |
| 114 | 6cdfb53f281778d2d4d211e86399ef79346bb87f | 1a2e2078b1d9a498348dc57adc985781b6961296 | Four orders, six lines, East/West 100 each, correct 200, naive 270, overcount 70. |

All six lab sources now contain in-file ON_ERROR_STOP, read-only transactions, PostgreSQL 18 major-version and database-name checks, local timeouts and rollback. These are source checks, not proof of isolation. Chapter 113 models replay and decision gates separately; it does not demonstrate atomic durable application or rejection of a real conflicting batch. Chapter 110 checks synthetic decisions, not actual recovery. No SQL was executed, no parser or comprehensive link audit was performed, and no independent editorial acceptance is claimed. Targeted cumulative review: 114/120, subject to tracker reconciliation. Next: 115–120, comprehensive static QA and isolated runtime evidence.
