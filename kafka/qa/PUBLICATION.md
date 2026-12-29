# Kafka Edition 2 publication assessment · December 28, 2026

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
