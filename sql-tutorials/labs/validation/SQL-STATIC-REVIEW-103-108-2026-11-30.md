# Targeted source review — Chapters 103–108 (2026-11-30)

Scope: current main Master TOC, README, STATUS-TRACKER and six chapter/lab pairs. Manual source-derived expected-output review only; no SQL execution, parser certification, independent editorial acceptance or production access.

| Chapter | Lab blob SHA | Calculated expectations and limitations |
|---|---|---|
| 103 | ece0c898392df29f0588d59ff3403de02bcb2b69 | Tenant 10 IDs 101,102,104 sum 90; tenant 20 IDs 103,105 sum 60; NULL context no matches, aggregate count/amount zero. Exact and aggregate multiset assertions. No real RLS. |
| 104 | 1167c8b69c9ce6d2eeb63b0738c3c5e77689f6fa | Four claims total 200; tenant 10 OPEN 60 PAID 40; tenant 20 OPEN 75 PAID 25; four masks a/b/c/d***@example.test; three complete fictional audit records. No real privilege or audit enforcement. |
| 105 | 7116ab6c9fc3e23a5d1244cb1e52d0a6663bfad6 | Five edges; reciprocal 101/102 pair gives two cycle edges; three other waiters; blockers 104 and 107. Only direct two-node cycles modeled; live current-session lock count is variable. No actual contention. |
| 106 | 03bd7898b8c0c2d9183de85b02bb86819ef1988e | Five rows, three copied, two missing/divergent (102,104), five compatible names, contract blocked. Six truth-table cases: only ready passes. No actual migration. |
| 107 | a732e0d294ba68f715e1a5bd6786bbdf21ffc8ef | Six candidate rows; duplicate group 103; invalid 104; orphan 105. Both snapshots four rows/100, but IDs 103/104 differ in amount, two differences each direction; promotion blocked. |
| 108 | e851d0ab8607a75ee55db018fab694de5111e2ed | A 5/35 within 10/45 and all flags true: ACCEPT; B 15/30 exceeds RPO: BLOCK; C 2/20 lacks app approval: BLOCK. No actual restore. |

All six labs contain in-file ON_ERROR_STOP, BEGIN READ ONLY, database and exact major-version guards, local timeouts and rollback. Database name/version alone do not establish isolation. All use exception-based assertions with bidirectional EXCEPT ALL for the primary fixture; 106 also checks six readiness cases. No contradiction found in the targeted arithmetic. These are not exhaustive negative tests: 104 audit completeness is count-based, 105 does not detect longer cycles, 106 lacks NULL readiness inputs, 107 tests a dirty batch only, 108 tests three fictional decisions rather than real recovery. Retain these limitations for runtime and editorial acceptance.

Chapter source blobs (103–108 respectively): 6cf6f0fac1b31b0824070b69ace851c1a7986a9d, 7cdfca1f01b1ab1051f05597369a2a7f8f6847f7, 547ba552f7afd3163db5e2f743488569ef273184, chapter 106 source inspected via README-linked path, ae46e9e494237dd257f0d9104412531f8fa52d94, 015929c8a5518f1339d9105084d7edfb85688900.

Cumulative targeted review after tracker reconciliation: 108/120; next 109–114. Runtime acceptance remains 0/120.
