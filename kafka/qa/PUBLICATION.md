# Kafka Edition 2 publication assessment · December 29, 2026

> Historical assessment: the draft-label recommendation is superseded by the December 30 educational release decision in the [validation tracker](../edition-2/VALIDATION.md). Test results, runtime limitations and the capstone HOLD decision remain unchanged.

**Ready for review as an educational draft.** Keep the draft label and the link to [validation limits](../edition-2/VALIDATION.md). No deployment was performed. The Chapter 120 decision remains **HOLD production traffic**. A successful website build cannot resolve the simulated 40-second freshness breach or the modeled shortfall of 180,000 events.

## Candidate and evidence

Reviewed draft PR #64 from `1dc0df19` against `1f983803`, including the ledger, tracker and preview checks added in this pass. The diff is confined to Kafka. Reproduction uses the [curriculum](../../.github/workflows/kafka-qa.yml), [inventory](../../.github/workflows/kafka-chapter-certification.yml) and [combined Pages build](../../.github/workflows/sql-tutorials-pages.yml) commands. Use a clean temporary checkout for the build steps and stop before upload.

| Check | Observed result |
|---|---|
| Curriculum | 120 consecutive chapters in 20 parts, 645 timed sections and 7,410 minutes. The one-cloud path removes twelve one-hour lessons. The Java 4.1.0 routing examples, Kafka 4.1.2 and Strimzi 1.0.1 lab, historical 4.2.0 upgrade and separate 1.4.0 operator example have distinct scopes. |
| Official references | [860 distinct ledger rows](../edition-2/source-review.csv) covering all 647 chapter and URL pairs across 313 destinations. The final pass added 33 points in 20 chapters from 11 sources. Checked producer and consumer defaults, strict ISR behavior, retention, placement, claim deletion, TLS identity, reauthentication, broker changes, Connect error handling, WAL limits and Streams guarantees. |
| Offline tests | All twelve chapter batches ran locally with Python 3.12. Passed 38 unit tests, seven capstone checks, 30 lag health cases and two inventory tests. Both workspace cleanup flags (013 and 018) lead to the disposable lab helper with container identity, private kubeconfig and context checks. No real environment was deleted. |
| Rendered content | Strict build of 126 pages, including six supporting pages. Verified canonical paths, search index, 15,120 ordered menu links and 1,465 internal article links including 302 byte-checked downloads. Compared 415 rendered blocks to source and checked 3,007 rows across 513 tables. The preview now checks code text and table width on every build. |
| Browser | Chromium 158 returned HTTP 200 and the expected chapter heading on all 120 routes under the project prefix. No document overflow at 1440 or 390 CSS pixels. All 26 disclosures opened. All 30 Mermaid diagrams produced a nonzero-width SVG without a syntax error icon. A search for idempotence opened Chapter 026. |
| Combined site | Recorded SHA-256 digests of 1,627 files before adding Kafka. All matched afterward. The portal linked to all seven course roots. Verified SQL, both PostgreSQL sites, MongoDB, Snowflake and Redis alongside Kafka. |

## What the results establish

The generic scanner reports PASS_WITH_REVIEW. Its 214 review entries are the 193 Bash and 21 Python examples separately syntax-checked by the edition checker. It parses 13 YAML and eight JSON blocks. Its 51 unchecked blocks include the 30 diagrams, eight PromQL, four Java, two CSV, two HTTP, two SQL and one each of Protobuf, HCL and diff. It treats 117 text and 12 properties blocks as outside its scope. See [batch evidence](sources/README.md) for separate checks. Syntax and rendering do not demonstrate execution.

The browser pass used a locally served preview and a cached copy of the theme's Mermaid 11 script. It checked the rendered SVGs inside the theme's closed shadow roots. The chapter article HTML was compared with the combined build. The check does not establish live CDN availability, accessibility conformance or visual correctness at every width.

A source mapping covers its recorded teaching point. The ledger does not enumerate every sentence or validate every provider combination. This pass did not re-fetch every external destination. The lab inventory still reports zero individually runtime-certified chapters. Managed environments, native Windows and WSL, sustained peak and full replay, regional fencing and failback, and independent review remain open.

After release approval, verify the deployed SHA, portal, all chapter routes, representative downloads, search and diagram delivery on GitHub Pages. Keep the Edition 1 archive intact.

---

## Historical assessment for PR #63 · December 28, 2026

**Recommendation.** The 120-chapter course can proceed to editorial review as an educational draft with the stated limitations. The capstone decision remains HOLD for production traffic. This audit covers the PR #63 candidate based on `20c006b`, including the inventory, navigation and tracker corrections in this change. No deployment was performed.

## Checks and results

| Area | Evidence |
|---|---|
| Structure | 120 consecutive chapters across 20 parts, 645 timed sections and seven extended lessons. Title, part, prerequisite route and previous/next checks include the last lesson's return to 001. |
| Technical consistency | Checked the Kafka 4.1.2 and Strimzi 1.0.1 lab baseline against the release selection, separate upgrade and simulated resource examples. Recomputed the order brief, replay budget and recovery decisions using the chapter regressions. |
| Regression | Ran the Kafka curriculum workflow's offline checks, 37 unit tests, 24 health-check cases and two inventory tests. Live batch evidence remains attached to the revisions in the [tracker](../edition-2/VALIDATION.md). |
| Inventory | The old scan counted both ends of a fence. The corrected scan found 413 blocks in 120 lessons, including 191 Bash and 13 YAML blocks. The site has two more blocks in supporting pages. Inspected the workspace cleanup warnings for 013 and 018 against the helper's context, node and kubeconfig checks. |
| Rendered site | Strict build of 126 pages with canonical routes and search entries. All 15,120 chapter menu entries were present in order. Verified 1,464 internal article links including 302 download links against source bytes. Checked 513 rendered tables and 26 expandable sections. |
| Shared artifact | Ran both build steps of the [Pages workflow](../../.github/workflows/sql-tutorials-pages.yml) locally with Python 3.12. All 1,627 files under the six sibling course directories retained their SHA-256 digests after Kafka was added. The seven portal destinations resolved. |
| References | Checked the chapter inventory and 236 source records against local references. No fresh external destination or claim-by-claim sweep was performed. |

## Limits and outstanding work

The generic block scanner reports PASS_WITH_REVIEW. Across all pages it parsed 21 blocks, marked 214 for review, left 51 outside its checks and classified 129 as non-applicable. Chapter-specific tests exercise many of these separately. A successful build does not show that every command ran.

The two generated inventories now link each chapter to its batch guide. The per-lab evidence fields remain empty until each objective has an attributable result. All 120 chapters remain individually uncertified. Before making stronger claims, verify the provider identity and network paths, managed services and costs, sustained peak and full replay, upgrades, regional fencing and failback. Windows and WSL execution and independent review remain open.

## Reproduction and release

From a clean trusted checkout run both Kafka workflows' verification commands. For the combined artifact use a separate clean checkout and the pinned Pages dependencies. From the SQL directory run the first build step, record a file digest manifest outside the build directory, then run the Kafka step with a fresh runner temporary directory and verify the manifest. Serve the artifact under the project prefix. Artifact upload and deployment are separate actions.

After approval, verify the deployed revision, portal, chapter routes, search, downloads and representative diagrams on GitHub Pages. Keep Edition 1 archived. Record any release exceptions separately from the production decision.
