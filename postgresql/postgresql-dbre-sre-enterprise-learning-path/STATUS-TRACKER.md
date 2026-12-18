# Progress and Validation Tracker

**Status date:** 2026-12-17

| Metric | Current state |
|---|---|
| Curriculum planned | 20/20 chapters |
| Chapter lessons authored | 20/20 |
| Chapter-specific labs authored | 20/20 |
| Semantic source reviews | 20/20 documented (not independently approved) |
| Documentation baseline | PostgreSQL 18 (effective 2026-11-06) — [policy](POSTGRESQL-18-BASELINE.md) |
| Version-pinned lesson/lab documentation links | Migrated to PostgreSQL 18 where present; exhaustive endpoint/anchor and semantic verification pending |
| Existing lab target | Chapters 01–20 lessons and lab READMEs source-migrated to PostgreSQL 18 (not executed); supporting scripts and complete static validation pending |
| Supporting non-README lab files | 4 inventoried (1 Kubernetes YAML; 3 Chapter 15 SQL), source-inspected; runtime not executed |
| Chapter 08 preflight syntax | Truncated PowerShell preflight repaired; runtime still untested |
| PostgreSQL 18 runtime-validated labs | 0/20 |
| Chapter inline-link inventories | 20/20 documented; 212/212 relative links resolved in pinned pre-change sweep; external exceptions and site checks pending |
| Runtime validation | 0/20 completed; deferred until after documentation publication |
| Documentation acceptance and GitHub Pages | Pending — existing `.github/workflows/sql-tutorials-pages.yml` stages SQL only; PostgreSQL site routes are not yet included. Preserve existing SQL Pages artifact when integrating. |
| Publication navigation check | README and MASTER-TOC reference 20 lessons and 20 labs; source references inspected, but generated-site link and external URL checks not rerun |
| Enterprise / production certification | Not assessed |

## Chapter status

| Chapter | Content | Lab | Runtime evidence | Review |
|---|---|---|---|---|
| 01 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 02 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 03 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 04 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 05 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 06 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 07 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 08 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 09 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 10 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 11 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 12 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 13 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 14 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 15 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 16 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 17 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 18 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 19 | Authored | PG18 source-migrated; not executed | Not executed | Pending |
| 20 | Authored | PG18 source-migrated; not executed | Not executed | Pending |

## Quality gates

1. **Content authored:** concept explanation, prerequisites, step-by-step instructions and expected result.
2. **Static review:** link, Markdown, SQL/shell syntax and risk-pattern checks.
3. **Runtime verified:** actual commands executed with sanitized evidence, version details, and observations.
4. **Independent review:** a second reviewer approves technical accuracy and safe usage.
5. **Production readiness:** separately scoped, with explicit change management, staging tests, and platform-owner approvals; not implied by course completion.

## Next chapter

**All 20 chapters authored; semantic source reviews recorded for all 20.** The [publication-preparation audit](validation/publication-preparation-2026-12-15.md) records the first parser-aware reference sweep and Chapter 01–05 PostgreSQL 18 source migration, including operational-safety improvements and limitations. Chapter 06–20 lesson/lab README source migration is now recorded complete. Next audit every supporting SQL/YAML/shell file, retry external-reference exceptions, review relative links and link semantics, and build and validate the educational site while preserving existing SQL pages. **Hands-on execution is explicitly deferred**; no lab runtime, independent sign-off, or production certification is implied by documentation acceptance. Complete the three publication gates before deploying: PostgreSQL 18 technical compatibility, operational safety, and documentation/navigation. Do not repeat the previously accepted three-fragment/ten-case regression checkpoint unless the inputs change.

## Important

This tracker belongs only to the 20-chapter enterprise learning path. The existing 100-chapter PostgreSQL tutorial has its own independent [progress tracker](../PROGRESS.md).
