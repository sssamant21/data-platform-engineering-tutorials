# Content provenance, similarity and rights audit — scoped pass with limitations

Baseline: `2475acfeedd687aac940aafcbec03e6fa134853d` (PR #74). Audit date: December 30, 2026, US Eastern. The published corpus remains an educational release, not a production certification or a guarantee against plagiarism.

## Coverage and methodology

| Measure | Count |
|---|---:|
| Published reading routes mapped to source | 842/842 |
| Homepages mapped | 7/7 |
| Prose blocks screened after correction | 39,124 |
| Fenced blocks, including diagram source | 12,794 |
| Markdown table rows screened | 19,858 |
| Text diagram blocks identified heuristically | 139 |
| Tracked standalone text code/configuration/lab assets screened | 742 |
| Distinct external cited destinations (excluding 178 same-repository links) | 1,830 |
| Additional independent destinations | 61 |
| Source attempts | 1,891 |
| Retrieved text available for comparison | 1,802 |
| Of cited external destinations | 1,753/1,830 |
| Of independent destinations | 49/61 |
| Page-to-source comparisons after corrections | 47,138 |
| Standalone asset-to-source comparisons | 1,337,084 |
| Sources not retrieved or insufficient | 89 |
| Extracted sources truncated | 4 |

Cited-source comparisons were targeted to the referring pages, while additional public sources were compared with all mapped pages. Independent sources included open textbooks, public university lecture notes and exercises, papers, course material, and public GitHub repositories. Some were previews or landing pages, not complete works. The scanner normalized text, searched contiguous 12-token matches, and flagged lexical overlap (5-token shingles with at least 35% coverage in a prose block of at least 28 tokens). Standalone asset candidate threshold was 18 contiguous tokens. These are lexical signals, not semantic or legal judgments. Internal links to the same repository were excluded from external attribution. No source text is redistributed in this evidence.

Public material included the BCcampus *Database Design* textbook, UC Berkeley CS 186 notes, Amazon Dynamo and Kafka research papers, public course exercises, product docs and public GitHub pages and referenced source files. The remaining 89 unavailable/insufficient and four truncated sources are recorded, not treated as cleared. No comprehensive subscription textbook/closed-source corpus, dedicated semantic plagiarism engine, image reverse search, ownership or contributor-history certification was performed.

## Manual dispositions and corrections

14 initial overlap signals were inspected. Several signals refer to the same code block. Seven published chapters were updated: MongoDB Ch 55, Redis Ch 12 and 15, Snowflake Ch 26, 31, 62 and 78.

- MongoDB 55: confirmed substantial structural overlap with the vendor's lock-view aggregation example; replaced it with a separately expressed grouped-marker observation and a direct reference. MongoDB documentation's stated noncommercial/share-alike terms warrant caution.
- Redis 12/15: short token-based release pattern matched vendor examples; rewrote release implementation using named local variables and an early return, with direct references.
- Snowflake 62/78: rephrased factual explanations and linked the relevant documentation immediately.
- Snowflake 26/31: retained necessary OpenSSL command syntax with adjacent source attribution.
- SQL 12 truth table and PostgreSQL 18 lock mode enumeration were retained as factual/standard terminology with existing references.

Post-correction scan: five residual signals—truth-table values, two identical standard command invocations now directly credited, and two references to the same list of PostgreSQL lock modes. No unresolved substantive copying candidate was identified by this bounded scan. This is not a claim of zero plagiarism or complete legal clearance.

The visible SVG is a repository-local clinic-booking architecture diagram; diagram source/labels were screened, but graphical similarity and original ownership were not independently established. No vendor logo files identified among scoped tracked image extensions.

## Engineering validation

Six mocked MongoDB lock-marker cases and six Lua runtime cases using a mocked Redis API passed; not live MongoDB or Redis certification. The repository's two website build steps ran locally using workflow-pinned MkDocs Material and BeautifulSoup dependencies (no upload step). All 842 reading routes and 7 homepages present, table/code/diagram counts match prior manifest, 29,144 unique local path/fragment pairs checked with no failures, and all 120 numbered Kafka titles retain Educational release. Existing deployment is left live until GitHub Actions publishes the correction.

Rights register: [THIRD-PARTY-LICENSES.md](../../../THIRD-PARTY-LICENSES.md). No blanket license applied; owner decision and verified rights are required.

## Evidence

- [Source and candidate inventory, before and after (gzip JSON)](audit-evidence.json.gz)
- [Candidate dispositions](candidate-dispositions.json)
- [Local website regression](buildcheck.json)

SHA-256 of the compressed evidence: `d5fb8503f901bb7b853ab00d6194a0f8082de7d06ac51d89184cc7119c5957b8`.
