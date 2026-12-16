# Documentation acceptance and publication preparation — 2026-12-15 (US Eastern)

**User decision:** Publication should follow the three documentation gates (PostgreSQL 18 technical compatibility, operational safety, reference/navigation). Hands-on execution is deferred and must not be represented as performed or as a prerequisite to educational publication. This is a partial checkpoint, not final acceptance.

## Reference and navigation baseline

Pinned source: Git commit `87bf14451e0e8f89f0bc44e2dce8b659f9565b1f`. Parsed 20 lessons, 20 lab READMEs, and four public supporting documents with Pandoc 3.1.11.1 GFM AST (links, images, raw HTML links, headings; code blocks excluded). Checked relative targets against the Git index so sparse checkout omission is not mistaken for a missing file. Of **212 relative occurrences, 212 resolved**; none used relative fragments. There were 270 external occurrences mapping to 115 unique destinations. The raw HTTP/HTML results of a bounded eight-worker GET sweep are retained in [publication-reference-sweep-2026-12-15.json](publication-reference-sweep-2026-12-15.json); [the reusable checker](check_publication_references.py) can be run from this track root using `python validation/check_publication_references.py /tmp/publication-reference-sweep.json` in a Git checkout with Pandoc. Historical validation files were excluded from public-reference counts.

| Outcome | Unique destinations |
|---|---:|
| HTTP 200 HTML, no fragment requested | 84 |
| Exact fragment present | 2 |
| HTTP 403 (AWS), access unverified | 13 |
| HTTP 404 (obsolete Docker guide) | 1 |
| HTTP 503 (PostgreSQL endpoint, retry required) | 7 |
| Timeout (PostgreSQL endpoint, retry required) | 8 |
| Total | 115 |

The prior exact-source three-anchor pass remains valid; this sweep encountered a transient 503 on one of those already-confirmed fragments. One HTTP 200 CloudNativePG landing page had an empty HTML title and needs semantic confirmation. The old PostgreSQL autovacuum configuration URL redirected to the PostgreSQL 18 vacuuming configuration page, which is now used directly in Chapter 13 and lab. The 404 Docker guide was replaced with the reachable official Docker run reference, retaining the official postgres image page as the source for image-specific instructions. Other access failures are not proof of broken links; retry with a lower-concurrency or alternate retrieval method and inspect destination content before acceptance. The count above is the pre-change snapshot, not a claim that the final site build, all reference semantics, or post-change external URLs were accepted.

## PostgreSQL 18 compatibility and safety — foundations batch

| Chapter | Source review/change | Remaining |
|---|---|---|
| 01 | Aligned lesson platform, runtime and troubleshooting to the existing Windows PowerShell PostgreSQL 18 lab; clarified the separate database logical restore is on the same instance. | No runtime; independent review pending. |
| 02 | Migrated shared-container preflight to exact Chapter 01 immutable identity, context, image ID, named PostgreSQL 18 volume and actual PGDATA; fail closed on occupied database; CHECK and FK negative tests now require SQLSTATEs 23514 and 23503 and unchanged row counts. | No runtime; no automated PowerShell/SQL execution. |
| 03 | Same safe PostgreSQL 18 shared-container gate; explicit second-session preflight; retain full ID for both sessions; fail closed on existence/create failure; exact SQLSTATE 23514 for negative CHECK exercise. | Interleaved SQL sequence source reviewed; runtime and independent review pending. |
| 04 | Corrected insertion versus write LSN semantics and migrated the WAL write/fsync counters to PostgreSQL 18's `pg_stat_io` WAL rows; retained cluster-wide/cumulative caveats and no forced checkpoints. Verified dedicated checkpointer and background writer view columns against official manual. | No observed WAL rates, timing or SQL output. |
| 05 | Same safe PostgreSQL 18 shared-container gate and fail-closed database creation; source-only query-plan lesson keeps read-only EXPLAIN ANALYZE and avoids guaranteed speedup claims. | No runtime query plans or performance measurements. |

Reference basis: [PostgreSQL 18 release notes](https://www.postgresql.org/docs/18/release-18.html), [system administration functions](https://www.postgresql.org/docs/18/functions-admin.html), [statistics views](https://www.postgresql.org/docs/18/monitoring-stats.html), [official image](https://hub.docker.com/_/postgres), [constraints](https://www.postgresql.org/docs/18/ddl-constraints.html), [isolation](https://www.postgresql.org/docs/18/transaction-iso.html), [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html). This scoped migration uses the existing documented semantic reviews as starting evidence. It is not exhaustive PostgreSQL 18 compatibility sign-off. No legacy PG17 volume is attached or reused.

The shared lab commands were inspected only, not executed. Re-ran the exact previously committed offline fragment test definitions: 10 cases passed (Python 3.12.16). Compiled the publication-reference checker; inspected the Markdown diff, including fenced code and links. No runtime SQL, Docker, PowerShell lab, cloud, destructive, or failover activity. Lab runtime status remains 0/20.

## Pages release plan and remaining gates

Existing GitHub Pages workflow `.github/workflows/sql-tutorials-pages.yml` deploys a whole-site SQL-only artifact on each run. A second independent Pages deployment would overwrite the existing SQL website; do not use it. When the three documentation gates are complete, extend the existing site workflow to stage both curricula into a combined artifact, retaining SQL routes, add a PostgreSQL landing and chapter/lab navigation, run the build and check generated links and served routes. No Pages changes or deployment in this checkpoint.

Next: Chapter 06–20 source-only PostgreSQL 18 migrations and safety reviews (especially HA/PITR, cleanup, negative tests, provider restrictions); retry/inspect unresolved external references and verify the final generated site. Publication remains pending. Label runtime evidence as pending and keep independent production approval separate.
