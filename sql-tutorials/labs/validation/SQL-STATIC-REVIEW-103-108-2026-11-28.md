# Targeted SQL source review — Chapters 103–108 (2026-11-28)

Scope: current main Master TOC, README, tracker and six chapter/lab pairs. Manual source-derived expected-output review only; no SQL execution, parser certification, independent editorial acceptance or production access.

| Chapter | Source-derived expectations | Limitations |
|---|---|---|
| 103 | Tenant 10 IDs 101/102/104 total 90; tenant 20 IDs 103/105 total 60; absent context zero; exact and aggregate multiset differences zero | Predicate model, not actual RLS |
| 104 | Four claims total 200; four groups; four masked emails; three complete audit events | No real privileges or logging; valid email fixture only |
| 105 | Five edges; reciprocal edges 101/102; three other edges; two distinct other blockers | Two-session cycles only; current-session lock inventory varies |
| 106 | Five orders, three copied, two missing and divergent, five compatible; contraction false; six truth-table cases (one true, five false) | No real DDL or concurrent writer test; NULL readiness inputs not covered |
| 107 | Six candidates, one duplicate group, one invalid row, one orphan; snapshots each four rows/100; two differences each direction; promotion blocked | Expected failure model, not production promotion certification |
| 108 | A 5/35 accepted; B 15/30 blocked by RPO; C 2/20 blocked by missing app sign-off | No real restore; RTO and other evidence failures not independently exercised |

All six SQL sources contain ON_ERROR_STOP, read-only transaction, database/version guards, statement/lock timeouts, exception assertions and rollback. Guards do not establish actual isolation. The 106 truth table is authored but unexecuted. No targeted arithmetic contradiction identified. Remaining limitations are runtime/integration coverage gaps.

## Reviewed sources
- [part-11-security-operations/103-row-level-security-and-data-access-policies.md](../../part-11-security-operations/103-row-level-security-and-data-access-policies.md)
- [labs/103-row-level-security-data-access-policies.sql](../../labs/103-row-level-security-data-access-policies.sql)
- [part-11-security-operations/104-sensitive-data-protection-masking-and-audit-requirements.md](../../part-11-security-operations/104-sensitive-data-protection-masking-and-audit-requirements.md)
- [labs/104-sensitive-data-masking-audit.sql](../../labs/104-sensitive-data-masking-audit.sql)
- [part-11-security-operations/105-locks-blocking-deadlocks-and-troubleshooting.md](../../part-11-security-operations/105-locks-blocking-deadlocks-and-troubleshooting.md)
- [labs/105-locks-blocking-deadlocks-troubleshooting.sql](../../labs/105-locks-blocking-deadlocks-troubleshooting.sql)
- [part-11-security-operations/106-backward-compatible-migrations-and-deployment-controls.md](../../part-11-security-operations/106-backward-compatible-migrations-and-deployment-controls.md)
- [labs/106-backward-compatible-migrations-deployment-controls.sql](../../labs/106-backward-compatible-migrations-deployment-controls.sql)
- [part-11-security-operations/107-data-quality-assertions-and-reconciliation-queries.md](../../part-11-security-operations/107-data-quality-assertions-and-reconciliation-queries.md)
- [labs/107-data-quality-assertions-reconciliation.sql](../../labs/107-data-quality-assertions-reconciliation.sql)
- [part-11-security-operations/108-backup-recovery-and-restore-validation-concepts.md](../../part-11-security-operations/108-backup-recovery-and-restore-validation-concepts.md)
- [labs/108-backup-recovery-restore-validation.sql](../../labs/108-backup-recovery-restore-validation.sql)

Prior checkpoint: 102/120 targeted reviews. This batch adds six distinct chapters, giving 108/120 targeted source reviews after publication and tracker reconciliation. Authored/published 120/120; scoped structural inspection previously reported 120/120; independent editorial acceptance 0/120; Markdown regression execution 0/16; PostgreSQL 18 runtime validation 0/120. Next: 109–114, then 115–120, comprehensive static QA and isolated runtime acceptance.
